"""
Agent C: The Engineer (Remediation)
====================================
Role: The "Fixer." Generates code solutions for violations.
Task: Receives errors from Auditor, generates specific HTML/JS fixes.
      Uses AI for contextual alt-text generation.
Tools: OpenAI GPT-4o (Vision), Code Parser.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Optional

from backend.models import (
    EngineerData,
    RemediationFix,
    ScanState,
    ScanStatus,
    Violation,
)

logger = logging.getLogger("complianceguard.engineer")


# ─── Fix Templates (Non-AI, rule-based) ──────────────────────────────────────

def _generate_rule_based_fix(violation: Violation) -> Optional[RemediationFix]:
    """
    Generate fixes using deterministic rules.
    Falls back to AI only when context is needed (e.g., alt text).
    """
    selector = violation.selector
    rule_id = violation.rule_id
    snippet = violation.html_snippet

    if rule_id == "image-alt":
        # Need AI for this - return a placeholder that AI will enhance
        return RemediationFix(
            violation_rule_id=rule_id,
            selector=selector,
            original_html=snippet,
            suggested_code=f"document.querySelector('{_escape_selector(selector)}').setAttribute('alt', 'Descriptive alt text for this image');",
            fix_description="Add descriptive alt text to this image",
            fix_type="attribute_add",
            confidence=0.5,  # Low confidence - needs AI enhancement
            ai_generated_alt_text="",
        )

    elif rule_id == "label":
        # Generate a label fix
        inp_type = _extract_attr(snippet, "type") or "text"
        inp_name = _extract_attr(snippet, "name") or _extract_attr(snippet, "id") or ""
        label_text = _guess_label(inp_name, inp_type)

        return RemediationFix(
            violation_rule_id=rule_id,
            selector=selector,
            original_html=snippet,
            suggested_code=f"""(function() {{
    var el = document.querySelector('{_escape_selector(selector)}');
    if (el && !el.getAttribute('aria-label')) {{
        el.setAttribute('aria-label', '{label_text}');
    }}
}})();""",
            fix_description=f"Add aria-label='{label_text}' to unlabeled form input",
            fix_type="attribute_add",
            confidence=0.75,
        )

    elif rule_id == "link-name":
        return RemediationFix(
            violation_rule_id=rule_id,
            selector=selector,
            original_html=snippet,
            suggested_code=f"""(function() {{
    var el = document.querySelector('{_escape_selector(selector)}');
    if (el && !el.getAttribute('aria-label') && !el.textContent.trim()) {{
        var href = el.getAttribute('href') || '';
        var label = href.replace(/[^a-zA-Z0-9]/g, ' ').trim() || 'Navigation link';
        el.setAttribute('aria-label', label);
    }}
}})();""",
            fix_description="Add aria-label to empty link element",
            fix_type="attribute_add",
            confidence=0.7,
        )

    elif rule_id == "button-name":
        return RemediationFix(
            violation_rule_id=rule_id,
            selector=selector,
            original_html=snippet,
            suggested_code=f"""(function() {{
    var el = document.querySelector('{_escape_selector(selector)}');
    if (el && !el.getAttribute('aria-label') && !el.textContent.trim()) {{
        el.setAttribute('aria-label', 'Button');
    }}
}})();""",
            fix_description="Add aria-label to unnamed button",
            fix_type="attribute_add",
            confidence=0.6,
        )

    elif rule_id == "html-has-lang":
        return RemediationFix(
            violation_rule_id=rule_id,
            selector="html",
            original_html="<html>",
            suggested_code="document.documentElement.setAttribute('lang', 'en');",
            fix_description="Set page language to English",
            fix_type="attribute_add",
            confidence=0.95,
        )

    elif rule_id == "color-contrast":
        return RemediationFix(
            violation_rule_id=rule_id,
            selector=selector,
            original_html=snippet,
            suggested_code=f"""(function() {{
    var el = document.querySelector('{_escape_selector(selector)}');
    if (el) {{
        var computedStyle = window.getComputedStyle(el);
        var bg = computedStyle.backgroundColor || '#ffffff';
        el.style.color = '#333333';  // High contrast dark text
    }}
}})();""",
            fix_description="Adjust text color to meet 4.5:1 contrast ratio",
            fix_type="style_change",
            confidence=0.6,
        )

    elif rule_id == "document-title":
        return RemediationFix(
            violation_rule_id=rule_id,
            selector="head",
            original_html="<head>",
            suggested_code="""(function() {
    if (!document.title || !document.title.trim()) {
        document.title = window.location.hostname + ' - Home';
    }
})();""",
            fix_description="Add a descriptive page title",
            fix_type="element_add",
            confidence=0.8,
        )

    elif rule_id in ("duplicate-id", "duplicate-id-active"):
        dup_id = _extract_attr(snippet, "id") or "unknown"
        return RemediationFix(
            violation_rule_id=rule_id,
            selector=selector,
            original_html=snippet,
            suggested_code=f"""(function() {{
    var els = document.querySelectorAll('#{_escape_selector(dup_id)}');
    for (var i = 1; i < els.length; i++) {{
        els[i].id = '{dup_id}-' + i;
    }}
}})();""",
            fix_description=f"Make duplicate ID '{dup_id}' unique by appending index",
            fix_type="attribute_change",
            confidence=0.85,
        )

    elif rule_id == "frame-title":
        src = _extract_attr(snippet, "src") or ""
        title = "Embedded content"
        if "youtube" in src.lower():
            title = "YouTube video player"
        elif "vimeo" in src.lower():
            title = "Vimeo video player"
        elif "map" in src.lower() or "google" in src.lower():
            title = "Google Maps embed"

        return RemediationFix(
            violation_rule_id=rule_id,
            selector=selector,
            original_html=snippet,
            suggested_code=f"document.querySelector('{_escape_selector(selector)}').setAttribute('title', '{title}');",
            fix_description=f"Add title='{title}' to iframe",
            fix_type="attribute_add",
            confidence=0.7,
        )

    elif rule_id == "meta-viewport":
        return RemediationFix(
            violation_rule_id=rule_id,
            selector="meta[name='viewport']",
            original_html=snippet,
            suggested_code="""(function() {
    var meta = document.querySelector('meta[name="viewport"]');
    if (meta) {
        var content = meta.getAttribute('content') || '';
        content = content.replace(/maximum-scale\\s*=\\s*[\\d.]+/gi, '');
        content = content.replace(/user-scalable\\s*=\\s*no/gi, 'user-scalable=yes');
        content = content.replace(/,\\s*,/g, ',').replace(/,\\s*$/,'');
        meta.setAttribute('content', content);
    }
})();""",
            fix_description="Enable viewport zoom/scaling for users with low vision",
            fix_type="attribute_change",
            confidence=0.9,
        )

    elif rule_id == "aria-hidden-focus":
        return RemediationFix(
            violation_rule_id=rule_id,
            selector=selector,
            original_html=snippet,
            suggested_code=f"""(function() {{
    var el = document.querySelector('{_escape_selector(selector)}');
    if (el && el.getAttribute('aria-hidden') === 'true') {{
        var focusable = el.querySelectorAll('a, button, input, select, textarea, [tabindex]');
        focusable.forEach(function(f) {{ f.setAttribute('tabindex', '-1'); }});
    }}
}})();""",
            fix_description="Prevent focus on elements hidden from assistive technology",
            fix_type="attribute_change",
            confidence=0.8,
        )

    return None


def _escape_selector(selector: str) -> str:
    """Escape a CSS selector for use in JS querySelector."""
    return selector.replace("'", "\\'").replace('"', '\\"')


def _extract_attr(html_snippet: str, attr_name: str) -> Optional[str]:
    """Extract an attribute value from an HTML snippet."""
    pattern = rf'{attr_name}\s*=\s*["\']([^"\']*)["\']'
    match = re.search(pattern, html_snippet, re.IGNORECASE)
    return match.group(1) if match else None


def _guess_label(name: str, inp_type: str) -> str:
    """Guess a label text based on input name/type."""
    name_lower = name.lower()
    label_map = {
        "email": "Email Address",
        "mail": "Email Address",
        "phone": "Phone Number",
        "tel": "Phone Number",
        "telephone": "Phone Number",
        "name": "Full Name",
        "fname": "First Name",
        "lname": "Last Name",
        "first_name": "First Name",
        "last_name": "Last Name",
        "firstname": "First Name",
        "lastname": "Last Name",
        "address": "Street Address",
        "city": "City",
        "state": "State",
        "zip": "ZIP Code",
        "zipcode": "ZIP Code",
        "postal": "Postal Code",
        "country": "Country",
        "company": "Company Name",
        "message": "Message",
        "comment": "Comment",
        "subject": "Subject",
        "password": "Password",
        "pass": "Password",
        "search": "Search",
        "query": "Search Query",
        "q": "Search",
        "url": "Website URL",
        "website": "Website URL",
        "username": "Username",
        "user": "Username",
    }

    for key, label in label_map.items():
        if key in name_lower:
            return label

    type_map = {
        "email": "Email Address",
        "tel": "Phone Number",
        "password": "Password",
        "search": "Search",
        "url": "Website URL",
        "number": "Number",
        "date": "Date",
        "time": "Time",
    }

    return type_map.get(inp_type, "Input Field")


async def _generate_alt_text_gemini(fix: RemediationFix, state: ScanState, api_key: str) -> RemediationFix:
    """Generate alt text using Google Gemini (google-genai SDK)."""
    from google import genai

    client = genai.Client(api_key=api_key)

    img_src = _extract_attr(fix.original_html, "src") or ""

    prompt = f"""You are a Senior Accessibility Developer. 
An image on a website has no alt text. Generate a descriptive, concise alt text for this image.

Image HTML: {fix.original_html}
Image Source: {img_src}
Page Title: {state.scout_data.page_title}
Page URL: {state.target_url}

Rules:
- Be specific and descriptive (not just "image" or "photo")
- Keep it under 125 characters
- Describe what the image likely shows based on the filename and context
- If it's clearly decorative, say "decorative"

Return ONLY the alt text, nothing else."""

    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt,
    )
    alt_text = response.text.strip().strip('"\'')

    fix.ai_generated_alt_text = alt_text
    fix.suggested_code = f"document.querySelector('{_escape_selector(fix.selector)}').setAttribute('alt', '{alt_text.replace(chr(39), chr(92)+chr(39))}');"
    fix.fix_description = f"Add AI-generated alt text: '{alt_text}'"
    fix.confidence = 0.85

    return fix


async def _generate_alt_text_openai(fix: RemediationFix, state: ScanState, api_key: str) -> RemediationFix:
    """Generate alt text using OpenAI GPT-4o (fallback)."""
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=api_key)

    img_src = _extract_attr(fix.original_html, "src") or ""

    prompt = f"""You are a Senior Accessibility Developer. 
An image on a website has no alt text. Generate a descriptive, concise alt text for this image.

Image HTML: {fix.original_html}
Image Source: {img_src}
Page Title: {state.scout_data.page_title}
Page URL: {state.target_url}

Rules:
- Be specific and descriptive (not just "image" or "photo")
- Keep it under 125 characters
- Describe what the image likely shows based on the filename and context
- If it's clearly decorative, say "decorative"

Return ONLY the alt text, nothing else."""

    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=100,
        temperature=0.3,
    )

    alt_text = response.choices[0].message.content.strip().strip('"\'')
    fix.ai_generated_alt_text = alt_text
    fix.suggested_code = f"document.querySelector('{_escape_selector(fix.selector)}').setAttribute('alt', '{alt_text.replace(chr(39), chr(92)+chr(39))}');"
    fix.fix_description = f"Add AI-generated alt text: '{alt_text}'"
    fix.confidence = 0.85

    return fix


async def _enhance_with_ai(fixes: list[RemediationFix], state: ScanState) -> list[RemediationFix]:
    """
    Enhance fixes with AI-generated contextual alt text.
    Uses Google Gemini as the primary provider, OpenAI as fallback.
    - Alt text generation using LLM context
    - Smarter label suggestions
    """
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    use_gemini = bool(gemini_key and not gemini_key.startswith("your-"))
    use_openai = bool(openai_key and not openai_key.startswith("sk-your"))

    if not use_gemini and not use_openai:
        logger.info("No AI API key configured (GEMINI_API_KEY or OPENAI_API_KEY), skipping AI enhancement")
        return fixes

    provider = "Gemini" if use_gemini else "OpenAI"
    logger.info(f"Using {provider} for AI-enhanced alt text generation")

    # Limit AI calls to avoid rate limits (max 15 images per scan)
    MAX_AI_CALLS = 15
    ai_calls = 0

    enhanced = []
    for fix in fixes:
        if fix.violation_rule_id == "image-alt" and fix.confidence < 0.7 and ai_calls < MAX_AI_CALLS:
            try:
                if use_gemini:
                    fix = await _generate_alt_text_gemini(fix, state, gemini_key)
                else:
                    fix = await _generate_alt_text_openai(fix, state, openai_key)
                ai_calls += 1
                logger.debug(f"AI alt text generated: {fix.ai_generated_alt_text}")
            except Exception as e:
                logger.warning(f"AI alt text generation failed for {fix.selector}: {e}")

        enhanced.append(fix)

    if ai_calls > 0:
        logger.info(f"AI enhanced {ai_calls} image alt texts using {provider}")

    return enhanced


async def run_engineer(state: ScanState) -> ScanState:
    """
    Agent C: The Engineer
    - Takes violations from the Auditor
    - Generates JS injection snippets for each fix
    - Optionally enhances with AI (alt text generation)
    - Produces a combined widget injection script
    """
    state.scan_status = ScanStatus.ENGINEERING
    state.progress_pct = 60
    state.progress_message = "🔧 Engineer: Generating remediation code..."
    logger.info(f"Engineer starting remediation for {state.auditor_data.total_violations} violations")

    engineer_data = EngineerData()

    try:
        violations = state.auditor_data.violations
        fixes = []
        manual_review_count = 0

        for i, violation in enumerate(violations):
            state.progress_message = f"🔧 Engineer: Fixing {i+1}/{len(violations)} - {violation.type}..."
            state.progress_pct = 60 + int((i / max(len(violations), 1)) * 15)

            fix = _generate_rule_based_fix(violation)
            if fix:
                fixes.append(fix)
                if fix.confidence < 0.7:
                    manual_review_count += 1
            else:
                # Generic fallback fix
                fixes.append(RemediationFix(
                    violation_rule_id=violation.rule_id,
                    selector=violation.selector,
                    original_html=violation.html_snippet,
                    suggested_code=f"// Manual fix required for: {violation.type} on {violation.selector}",
                    fix_description=f"Manual review needed: {violation.failure_summary}",
                    fix_type="manual",
                    confidence=0.0,
                ))
                manual_review_count += 1

        # AI enhancement pass
        state.progress_message = "🤖 Engineer: AI-enhancing contextual fixes..."
        state.progress_pct = 75
        fixes = await _enhance_with_ai(fixes, state)

        # Build combined widget injection script
        auto_fix_scripts = [f.suggested_code for f in fixes if f.confidence >= 0.6 and not f.suggested_code.startswith("//")]
        widget_script = """// ComplianceGuard Auto-Remediation Script
// Generated automatically - review before deploying to production
(function() {
    'use strict';
    
    // Wait for DOM ready
    function ready(fn) {
        if (document.readyState !== 'loading') fn();
        else document.addEventListener('DOMContentLoaded', fn);
    }
    
    ready(function() {
        try {
""" + "\n\n".join(f"            {script}" for script in auto_fix_scripts) + """
        } catch(e) {
            console.error('ComplianceGuard remediation error:', e);
        }
    });
})();"""

        engineer_data.fixes = fixes
        engineer_data.total_fixes = len(fixes)
        engineer_data.auto_fixable = sum(1 for f in fixes if f.confidence >= 0.6)
        engineer_data.manual_review_needed = manual_review_count
        engineer_data.widget_injection_script = widget_script

        state.engineer_data = engineer_data
        state.progress_pct = 80
        state.progress_message = f"✅ Engineer: Generated {len(fixes)} fixes ({engineer_data.auto_fixable} auto-fixable)"
        logger.info(f"Engineer complete: {len(fixes)} fixes, {engineer_data.auto_fixable} auto-fixable")

    except Exception as e:
        logger.error(f"Engineer failed: {e}", exc_info=True)
        state.error = f"Engineer Agent failed: {str(e)}"
        state.scan_status = ScanStatus.FAILED

    return state
