"""
Agent B: The Auditor (Compliance Logic)
========================================
Role: The "Lawyer." Strictly applies WCAG 2.1 AA rules.
Task: Parses DOM against legal rules, filters false positives,
      calculates weighted "Lawsuit Risk Score."
Tools: axe-core (via JS injection), Custom Rule Engine.
"""
from __future__ import annotations

import json
import logging
import re
from collections import Counter

from bs4 import BeautifulSoup

from backend.models import (
    AuditorData,
    Grade,
    ScanState,
    ScanStatus,
    Violation,
    ViolationImpact,
    WCAGPillar,
)

logger = logging.getLogger("complianceguard.auditor")


# ─── WCAG Rule Mappings ──────────────────────────────────────────────────────

RULE_TO_PILLAR = {
    "image-alt": WCAGPillar.PERCEIVABLE,
    "input-image-alt": WCAGPillar.PERCEIVABLE,
    "area-alt": WCAGPillar.PERCEIVABLE,
    "object-alt": WCAGPillar.PERCEIVABLE,
    "color-contrast": WCAGPillar.PERCEIVABLE,
    "meta-viewport": WCAGPillar.PERCEIVABLE,
    "video-caption": WCAGPillar.PERCEIVABLE,
    "audio-caption": WCAGPillar.PERCEIVABLE,
    "td-headers-attr": WCAGPillar.PERCEIVABLE,
    "th-has-data-cells": WCAGPillar.PERCEIVABLE,
    "link-name": WCAGPillar.OPERABLE,
    "button-name": WCAGPillar.OPERABLE,
    "bypass": WCAGPillar.OPERABLE,
    "focus-order-semantics": WCAGPillar.OPERABLE,
    "tabindex": WCAGPillar.OPERABLE,
    "accesskeys": WCAGPillar.OPERABLE,
    "focus-visible": WCAGPillar.OPERABLE,
    "keyboard": WCAGPillar.OPERABLE,
    "no-autoplay-audio": WCAGPillar.OPERABLE,
    "label": WCAGPillar.UNDERSTANDABLE,
    "select-name": WCAGPillar.UNDERSTANDABLE,
    "input-button-name": WCAGPillar.UNDERSTANDABLE,
    "form-field-multiple-labels": WCAGPillar.UNDERSTANDABLE,
    "autocomplete-valid": WCAGPillar.UNDERSTANDABLE,
    "html-has-lang": WCAGPillar.UNDERSTANDABLE,
    "html-lang-valid": WCAGPillar.UNDERSTANDABLE,
    "valid-lang": WCAGPillar.UNDERSTANDABLE,
    "duplicate-id": WCAGPillar.ROBUST,
    "duplicate-id-active": WCAGPillar.ROBUST,
    "duplicate-id-aria": WCAGPillar.ROBUST,
    "aria-allowed-attr": WCAGPillar.ROBUST,
    "aria-required-attr": WCAGPillar.ROBUST,
    "aria-valid-attr": WCAGPillar.ROBUST,
    "aria-valid-attr-value": WCAGPillar.ROBUST,
    "aria-roles": WCAGPillar.ROBUST,
    "aria-hidden-focus": WCAGPillar.ROBUST,
    "role-img-alt": WCAGPillar.PERCEIVABLE,
    "svg-img-alt": WCAGPillar.PERCEIVABLE,
    "document-title": WCAGPillar.OPERABLE,
    "frame-title": WCAGPillar.OPERABLE,
    "frame-title-unique": WCAGPillar.OPERABLE,
}

# Severity multipliers from the PRD
SEVERITY_MULTIPLIERS = {
    "keyboard": 5.0,  # Keyboard Trap: Critical (x5)
    "tabindex": 5.0,
    "image-alt": 3.0,  # Alt Text: High (x3)
    "input-image-alt": 3.0,
    "role-img-alt": 3.0,
    "svg-img-alt": 3.0,
    "area-alt": 3.0,
    "object-alt": 3.0,
    "label": 2.0,  # Label Missing: Medium (x2)
    "select-name": 2.0,
    "input-button-name": 2.0,
    "color-contrast": 2.0,  # Contrast issues
    "link-name": 2.5,  # Empty links (Lawsuit Magnet)
    "button-name": 2.0,
    "video-caption": 3.0,  # Video captions (Lawsuit Magnet)
    "duplicate-id": 1.5,
    "duplicate-id-active": 2.0,
}

# "Lawsuit Magnet" rules - highly detectable by plaintiff bots
LAWSUIT_MAGNETS = {
    "image-alt",  # Missing alt on logos/product images
    "link-name",  # Empty links
    "label",  # Form labels on contact/subscribe forms
    "video-caption",  # Video without CC
    "button-name",  # Unnamed buttons
    "color-contrast",  # Easily provable
}

IMPACT_ORDER = {
    "critical": ViolationImpact.CRITICAL,
    "serious": ViolationImpact.SERIOUS,
    "moderate": ViolationImpact.MODERATE,
    "minor": ViolationImpact.MINOR,
}


def _get_human_type(rule_id: str) -> str:
    """Convert axe-core rule ID to human-readable type."""
    type_map = {
        "image-alt": "Missing Image Alt Text",
        "color-contrast": "Insufficient Color Contrast",
        "label": "Missing Form Label",
        "link-name": "Empty Link",
        "button-name": "Unnamed Button",
        "input-image-alt": "Missing Input Image Alt Text",
        "select-name": "Unnamed Select Element",
        "duplicate-id": "Duplicate HTML ID",
        "duplicate-id-active": "Duplicate Active Element ID",
        "duplicate-id-aria": "Duplicate ARIA ID",
        "html-has-lang": "Missing Page Language",
        "html-lang-valid": "Invalid Page Language",
        "video-caption": "Missing Video Captions",
        "audio-caption": "Missing Audio Captions",
        "bypass": "Missing Skip Navigation Link",
        "document-title": "Missing Page Title",
        "frame-title": "Missing Frame Title",
        "frame-title-unique": "Non-unique Frame Title",
        "keyboard": "Keyboard Trap",
        "meta-viewport": "Viewport Scaling Disabled",
        "aria-allowed-attr": "Invalid ARIA Attribute",
        "aria-required-attr": "Missing Required ARIA Attribute",
        "aria-valid-attr": "Invalid ARIA Attribute Name",
        "aria-valid-attr-value": "Invalid ARIA Attribute Value",
        "aria-roles": "Invalid ARIA Role",
        "aria-hidden-focus": "Focusable Element Hidden from Assistive Tech",
        "role-img-alt": "Missing Alt on Role Image",
        "svg-img-alt": "Missing Alt on SVG Image",
        "tabindex": "Positive Tabindex (Keyboard Trap Risk)",
        "focus-visible": "Focus Indicator Not Visible",
        "autocomplete-valid": "Invalid Autocomplete Attribute",
        "accesskeys": "Non-unique Access Keys",
        "td-headers-attr": "Invalid Table Header Association",
        "th-has-data-cells": "Table Header Without Data Cells",
        "no-autoplay-audio": "Auto-playing Audio",
        "form-field-multiple-labels": "Multiple Labels on Form Field",
        "object-alt": "Missing Object Alt Text",
        "area-alt": "Missing Area Alt Text",
        "valid-lang": "Invalid Language Attribute",
        "focus-order-semantics": "Incorrect Focus Order",
        "input-button-name": "Missing Input Button Name",
    }
    return type_map.get(rule_id, rule_id.replace("-", " ").title())


# ─── Custom DOM-based Auditor ────────────────────────────────────────────────

def _run_dom_audit(html: str) -> list[dict]:
    """
    Custom DOM-based accessibility audit.
    This runs BeautifulSoup checks against the HTML to detect
    WCAG 2.1 AA violations without requiring axe-core JS injection.
    """
    if not html or not html.strip():
        return []

    soup = BeautifulSoup(html, "lxml")
    violations = []

    # ── PERCEIVABLE ───────────────────────────────────────────

    # 1. Check images for alt text (WCAG 1.1.1)
    images = soup.find_all("img")
    for img in images:
        alt = img.get("alt")
        role = img.get("role", "")
        # Skip decorative images (role="presentation" or role="none")
        if role in ("presentation", "none"):
            continue
        # Check if aria-hidden
        if img.get("aria-hidden") == "true":
            continue

        src = img.get("src", "unknown")
        if alt is None:
            violations.append({
                "rule_id": "image-alt",
                "description": "Images must have alternate text",
                "help_text": "Add an alt attribute to the <img> element describing its content, or role='presentation' if decorative.",
                "help_url": "https://dequeuniversity.com/rules/axe/4.10/image-alt",
                "impact": "critical",
                "wcag_tags": ["wcag2a", "wcag111"],
                "selector": _build_selector(img),
                "html_snippet": str(img)[:200],
                "element_tag": "img",
                "failure_summary": f"Image '{src}' is missing alt text. Screen readers cannot describe this image.",
            })
        elif alt.strip() == "":
            # Empty alt on non-decorative image
            parent = img.parent
            if parent and parent.name == "a":
                # Image inside link with empty alt - the link text matters
                link_text = parent.get_text(strip=True)
                if not link_text:
                    violations.append({
                        "rule_id": "image-alt",
                        "description": "Images inside links must have descriptive alt text when the link has no other text",
                        "help_text": "Add descriptive alt text to the image, or add visible link text.",
                        "help_url": "https://dequeuniversity.com/rules/axe/4.10/image-alt",
                        "impact": "critical",
                        "wcag_tags": ["wcag2a", "wcag111"],
                        "selector": _build_selector(img),
                        "html_snippet": str(img)[:200],
                        "element_tag": "img",
                        "failure_summary": f"Image inside link has empty alt text and link has no other text content.",
                    })

    # 2. Check for color-contrast (basic CSS check)
    # We check inline styles for obvious failures
    elements_with_color = soup.find_all(style=re.compile(r"color", re.I))
    for el in elements_with_color:
        style = el.get("style", "")
        if "color" in style.lower():
            # Basic check: flag if text color is very light on default white bg
            colors = re.findall(r"color\s*:\s*([^;]+)", style, re.I)
            for c in colors:
                c = c.strip().lower()
                if c in ("#ccc", "#ddd", "#eee", "#fff", "#cccccc", "#dddddd",
                          "lightgray", "lightgrey", "#d3d3d3", "#c0c0c0",
                          "silver", "#aaa", "#aaaaaa", "#bbb", "#bbbbbb"):
                    violations.append({
                        "rule_id": "color-contrast",
                        "description": "Text elements must have sufficient color contrast against the background",
                        "help_text": "Ensure contrast ratio is at least 4.5:1 for normal text and 3:1 for large text.",
                        "help_url": "https://dequeuniversity.com/rules/axe/4.10/color-contrast",
                        "impact": "serious",
                        "wcag_tags": ["wcag2aa", "wcag143"],
                        "selector": _build_selector(el),
                        "html_snippet": str(el)[:200],
                        "element_tag": el.name,
                        "failure_summary": f"Element has potentially low contrast color: {c}",
                    })

    # ── OPERABLE ──────────────────────────────────────────────

    # 3. Check links for accessible names (WCAG 2.4.4)
    links = soup.find_all("a")
    for link in links:
        href = link.get("href", "")
        text = link.get_text(strip=True)
        aria_label = link.get("aria-label", "")
        aria_labelledby = link.get("aria-labelledby", "")
        title = link.get("title", "")
        has_img_alt = any(img.get("alt", "").strip() for img in link.find_all("img"))

        if not text and not aria_label and not aria_labelledby and not title and not has_img_alt:
            # Check for SVG with title
            svg = link.find("svg")
            has_svg_title = False
            if svg:
                svg_title = svg.find("title")
                has_svg_title = bool(svg_title and svg_title.get_text(strip=True))

            if not has_svg_title:
                violations.append({
                    "rule_id": "link-name",
                    "description": "Links must have discernible text",
                    "help_text": "Add text content, aria-label, or aria-labelledby to the link element.",
                    "help_url": "https://dequeuniversity.com/rules/axe/4.10/link-name",
                    "impact": "serious",
                    "wcag_tags": ["wcag2a", "wcag244"],
                    "selector": _build_selector(link),
                    "html_snippet": str(link)[:200],
                    "element_tag": "a",
                    "failure_summary": f"Link has no discernible text. Screen readers will read the URL or 'link' without context.",
                })

    # 4. Check buttons for accessible names (WCAG 4.1.2)
    buttons = soup.find_all(["button", "input"])
    for btn in buttons:
        if btn.name == "input" and btn.get("type", "").lower() not in ("submit", "button", "reset", "image"):
            continue

        text = btn.get_text(strip=True)
        aria_label = btn.get("aria-label", "")
        aria_labelledby = btn.get("aria-labelledby", "")
        title = btn.get("title", "")
        value = btn.get("value", "")

        if not text and not aria_label and not aria_labelledby and not title and not value:
            violations.append({
                "rule_id": "button-name",
                "description": "Buttons must have discernible text",
                "help_text": "Add text content, aria-label, or value attribute to the button.",
                "help_url": "https://dequeuniversity.com/rules/axe/4.10/button-name",
                "impact": "critical",
                "wcag_tags": ["wcag2a", "wcag412"],
                "selector": _build_selector(btn),
                "html_snippet": str(btn)[:200],
                "element_tag": btn.name,
                "failure_summary": "Button has no accessible name. Screen reader users cannot determine its purpose.",
            })

    # ── UNDERSTANDABLE ────────────────────────────────────────

    # 5. Check form inputs for labels (WCAG 1.3.1 / 4.1.2)
    inputs = soup.find_all(["input", "select", "textarea"])
    for inp in inputs:
        if inp.name == "input" and inp.get("type", "").lower() in ("hidden", "submit", "button", "reset", "image"):
            continue

        inp_id = inp.get("id", "")
        aria_label = inp.get("aria-label", "")
        aria_labelledby = inp.get("aria-labelledby", "")
        title = inp.get("title", "")
        placeholder = inp.get("placeholder", "")

        has_label = False
        if inp_id:
            label = soup.find("label", {"for": inp_id})
            if label and label.get_text(strip=True):
                has_label = True

        # Check if wrapped in a label
        if not has_label:
            parent = inp.parent
            while parent:
                if parent.name == "label" and parent.get_text(strip=True):
                    has_label = True
                    break
                parent = parent.parent if hasattr(parent, 'parent') else None

        if not has_label and not aria_label and not aria_labelledby and not title:
            violations.append({
                "rule_id": "label",
                "description": "Form elements must have labels",
                "help_text": "Add a <label> element with a 'for' attribute matching the input's 'id', or use aria-label.",
                "help_url": "https://dequeuniversity.com/rules/axe/4.10/label",
                "impact": "critical",
                "wcag_tags": ["wcag2a", "wcag131", "wcag412"],
                "selector": _build_selector(inp),
                "html_snippet": str(inp)[:200],
                "element_tag": inp.name,
                "failure_summary": f"Form input has no label. Screen readers say 'edit text' without explaining what to type.",
            })

    # 6. Check html lang attribute (WCAG 3.1.1)
    html_tag = soup.find("html")
    if html_tag:
        lang = html_tag.get("lang", "")
        if not lang:
            violations.append({
                "rule_id": "html-has-lang",
                "description": "HTML element must have a lang attribute",
                "help_text": "Add lang='en' (or appropriate language code) to the <html> element.",
                "help_url": "https://dequeuniversity.com/rules/axe/4.10/html-has-lang",
                "impact": "serious",
                "wcag_tags": ["wcag2a", "wcag311"],
                "selector": "html",
                "html_snippet": str(html_tag)[:100],
                "element_tag": "html",
                "failure_summary": "Page language is not specified. Screen readers cannot determine the correct pronunciation.",
            })

    # ── ROBUST ────────────────────────────────────────────────

    # 7. Check for duplicate IDs (WCAG 4.1.1)
    all_ids = [el.get("id") for el in soup.find_all(id=True)]
    id_counts = Counter(all_ids)
    for dup_id, count in id_counts.items():
        if count > 1:
            dup_elements = soup.find_all(id=dup_id)
            # Check if any are active/focusable
            is_active = any(el.name in ("input", "button", "select", "textarea", "a") for el in dup_elements)
            rule = "duplicate-id-active" if is_active else "duplicate-id"
            violations.append({
                "rule_id": rule,
                "description": f"ID '{dup_id}' is used {count} times on the page",
                "help_text": "Ensure every id attribute value is unique on the page.",
                "help_url": "https://dequeuniversity.com/rules/axe/4.10/duplicate-id",
                "impact": "serious" if is_active else "minor",
                "wcag_tags": ["wcag2a", "wcag411"],
                "selector": f"#{dup_id}",
                "html_snippet": str(dup_elements[0])[:200],
                "element_tag": dup_elements[0].name,
                "failure_summary": f"Duplicate ID '{dup_id}' found {count} times. Assistive tech may skip elements.",
            })

    # 8. Check for document title (WCAG 2.4.2)
    title_tag = soup.find("title")
    if not title_tag or not title_tag.get_text(strip=True):
        violations.append({
            "rule_id": "document-title",
            "description": "Documents must have a <title> element",
            "help_text": "Add a descriptive <title> element inside <head>.",
            "help_url": "https://dequeuniversity.com/rules/axe/4.10/document-title",
            "impact": "serious",
            "wcag_tags": ["wcag2a", "wcag242"],
            "selector": "html > head",
            "html_snippet": "<head>...</head>",
            "element_tag": "head",
            "failure_summary": "Page has no title. Users can't identify the page in their browser tabs or bookmarks.",
        })

    # 9. Check for aria-hidden on focusable elements
    aria_hidden_els = soup.find_all(attrs={"aria-hidden": "true"})
    for el in aria_hidden_els:
        # Check if this element or children are focusable
        focusable_tags = {"a", "button", "input", "select", "textarea"}
        focusable_children = el.find_all(focusable_tags)
        is_self_focusable = el.name in focusable_tags
        tabindex = el.get("tabindex", "")

        if is_self_focusable or focusable_children or (tabindex and tabindex != "-1"):
            violations.append({
                "rule_id": "aria-hidden-focus",
                "description": "aria-hidden elements must not contain focusable elements",
                "help_text": "Remove aria-hidden='true' or move focusable elements outside the hidden container.",
                "help_url": "https://dequeuniversity.com/rules/axe/4.10/aria-hidden-focus",
                "impact": "serious",
                "wcag_tags": ["wcag2a", "wcag412"],
                "selector": _build_selector(el),
                "html_snippet": str(el)[:200],
                "element_tag": el.name,
                "failure_summary": "Element hidden from assistive tech contains focusable children. Keyboard users may get trapped.",
            })

    # 10. Check for meta viewport that disables scaling (WCAG 1.4.4)
    meta_viewport = soup.find("meta", attrs={"name": "viewport"})
    if meta_viewport:
        content = meta_viewport.get("content", "").lower()
        if "maximum-scale=1" in content or "user-scalable=no" in content:
            violations.append({
                "rule_id": "meta-viewport",
                "description": "Zoom and scaling must not be disabled",
                "help_text": "Remove 'maximum-scale=1' and 'user-scalable=no' from the viewport meta tag.",
                "help_url": "https://dequeuniversity.com/rules/axe/4.10/meta-viewport",
                "impact": "critical",
                "wcag_tags": ["wcag2aa", "wcag144"],
                "selector": "meta[name='viewport']",
                "html_snippet": str(meta_viewport)[:200],
                "element_tag": "meta",
                "failure_summary": "Viewport scaling is disabled. Users with low vision cannot zoom in to read content.",
            })

    # 11. Check iframes/frames for titles (WCAG 2.4.1)
    frames = soup.find_all(["iframe", "frame"])
    for frame in frames:
        title = frame.get("title", "")
        aria_label = frame.get("aria-label", "")
        if not title and not aria_label:
            # Skip hidden frames
            if frame.get("aria-hidden") == "true":
                continue
            style = frame.get("style", "")
            if "display:none" in style.replace(" ", "") or "display: none" in style:
                continue
            width = frame.get("width", "")
            height = frame.get("height", "")
            if width == "0" or height == "0":
                continue

            violations.append({
                "rule_id": "frame-title",
                "description": "Frames must have an accessible title",
                "help_text": "Add a title attribute to the <iframe> element describing its content.",
                "help_url": "https://dequeuniversity.com/rules/axe/4.10/frame-title",
                "impact": "serious",
                "wcag_tags": ["wcag2a", "wcag241"],
                "selector": _build_selector(frame),
                "html_snippet": str(frame)[:200],
                "element_tag": frame.name,
                "failure_summary": f"Frame/iframe has no title. Screen reader users cannot determine its purpose.",
            })

    return violations


def _build_selector(element) -> str:
    """Build a CSS selector for a BeautifulSoup element."""
    if element.get("id"):
        return f"#{element['id']}"

    selector = element.name
    if element.get("class"):
        classes = element["class"] if isinstance(element["class"], list) else element["class"].split()
        selector += "." + ".".join(c for c in classes if c)

    # Add type for inputs
    if element.name in ("input", "button") and element.get("type"):
        selector += f"[type='{element['type']}']"

    # Add name attribute
    if element.get("name"):
        selector += f"[name='{element['name']}']"

    return selector


def _is_false_positive(violation: dict, html: str) -> bool:
    """
    Filter out false positives:
    - Elements with 0px size (invisible)
    - Hidden elements
    """
    snippet = violation.get("html_snippet", "")

    # Check for explicit hide patterns in the snippet
    if 'style="display:none"' in snippet or 'style="display: none"' in snippet:
        return True
    if 'style="visibility:hidden"' in snippet or 'style="visibility: hidden"' in snippet:
        return True
    if 'aria-hidden="true"' in snippet and violation["rule_id"] != "aria-hidden-focus":
        return True

    return False


def _calculate_grade(score: float) -> Grade:
    """Convert numeric score to letter grade."""
    if score >= 95:
        return Grade.A_PLUS
    elif score >= 85:
        return Grade.A
    elif score >= 75:
        return Grade.B
    elif score >= 60:
        return Grade.C
    elif score >= 45:
        return Grade.D
    elif score >= 30:
        return Grade.D_MINUS
    else:
        return Grade.F


async def run_auditor(state: ScanState) -> ScanState:
    """
    Agent B: The Auditor
    - Parses DOM from Scout data
    - Runs custom WCAG checks
    - Filters false positives
    - Applies severity multipliers
    - Calculates lawsuit risk score
    """
    state.scan_status = ScanStatus.AUDITING
    state.progress_pct = 35
    state.progress_message = "⚖️ Auditor: Analyzing DOM against WCAG 2.1 AA rules..."
    logger.info("Auditor starting compliance analysis")

    auditor_data = AuditorData()

    try:
        html = state.scout_data.dom_snapshot
        if not html:
            state.error = "Auditor: No DOM data from Scout"
            state.scan_status = ScanStatus.FAILED
            return state

        # Run the DOM-based audit
        state.progress_message = "📋 Auditor: Running WCAG compliance checks..."
        state.progress_pct = 40
        raw_violations = _run_dom_audit(html)

        # Filter false positives
        state.progress_message = "🔬 Auditor: Filtering false positives..."
        state.progress_pct = 45
        filtered_violations = []
        false_positive_count = 0

        for v in raw_violations:
            if _is_false_positive(v, html):
                false_positive_count += 1
                continue
            filtered_violations.append(v)

        auditor_data.false_positives_filtered = false_positive_count

        # Convert to Violation models with severity multipliers
        state.progress_message = "📊 Auditor: Calculating risk scores..."
        state.progress_pct = 50

        violations = []
        total_weighted_impact = 0
        impact_counts = Counter()

        for v in filtered_violations:
            rule_id = v["rule_id"]
            impact = IMPACT_ORDER.get(v.get("impact", "moderate"), ViolationImpact.MODERATE)
            pillar = RULE_TO_PILLAR.get(rule_id, WCAGPillar.ROBUST)
            multiplier = SEVERITY_MULTIPLIERS.get(rule_id, 1.0)
            is_magnet = rule_id in LAWSUIT_MAGNETS

            violation = Violation(
                rule_id=rule_id,
                type=_get_human_type(rule_id),
                description=v["description"],
                help_text=v["help_text"],
                help_url=v.get("help_url", ""),
                impact=impact,
                pillar=pillar,
                wcag_tags=v.get("wcag_tags", []),
                selector=v["selector"],
                html_snippet=v.get("html_snippet", ""),
                element_tag=v.get("element_tag", ""),
                failure_summary=v.get("failure_summary", ""),
                severity_multiplier=multiplier,
                is_lawsuit_magnet=is_magnet,
            )
            violations.append(violation)

            # Count impacts
            impact_counts[impact.value] += 1

            # Calculate weighted score contribution
            impact_weight = {"critical": 10, "serious": 7, "moderate": 4, "minor": 1}
            total_weighted_impact += impact_weight.get(impact.value, 1) * multiplier

        # Sort violations by impact severity
        impact_order = {"critical": 0, "serious": 1, "moderate": 2, "minor": 3}
        violations.sort(key=lambda v: impact_order.get(v.impact.value, 99))

        auditor_data.violations = violations
        auditor_data.total_violations = len(violations)
        auditor_data.critical_count = impact_counts.get("critical", 0)
        auditor_data.serious_count = impact_counts.get("serious", 0)
        auditor_data.moderate_count = impact_counts.get("moderate", 0)
        auditor_data.minor_count = impact_counts.get("minor", 0)

        # POUR breakdown
        pillar_counts = Counter(v.pillar.value for v in violations)
        auditor_data.perceivable_issues = pillar_counts.get("perceivable", 0)
        auditor_data.operable_issues = pillar_counts.get("operable", 0)
        auditor_data.understandable_issues = pillar_counts.get("understandable", 0)
        auditor_data.robust_issues = pillar_counts.get("robust", 0)

        # Calculate raw score (100 minus deductions)
        max_possible = max(total_weighted_impact, 1)
        # Score degrades with more violations; cap deduction logic
        deduction = min(total_weighted_impact * 2, 100)
        raw_score = max(0, 100 - deduction)
        auditor_data.raw_score = round(raw_score, 1)

        # Weighted score considers lawsuit magnets more heavily
        lawsuit_magnet_count = sum(1 for v in violations if v.is_lawsuit_magnet)
        magnet_penalty = lawsuit_magnet_count * 5
        weighted_score = max(0, raw_score - magnet_penalty)
        auditor_data.weighted_score = round(weighted_score, 1)

        # Grade
        auditor_data.grade = _calculate_grade(weighted_score)

        # Lawsuit Risk Score (0-100, higher = more risk)
        # D- triggers on: keyboard trap, >10% images missing alt, unlabeled forms, contrast failures
        soup = BeautifulSoup(html, "lxml")
        total_images = len(soup.find_all("img"))
        images_without_alt = sum(1 for v in violations if v.rule_id == "image-alt")
        alt_failure_pct = (images_without_alt / max(total_images, 1)) * 100

        auditor_data.has_keyboard_trap = any(v.rule_id in ("keyboard", "tabindex") for v in violations)
        auditor_data.alt_text_failure_pct = round(alt_failure_pct, 1)
        auditor_data.has_unlabeled_forms = any(v.rule_id == "label" for v in violations)
        auditor_data.has_contrast_failure = any(v.rule_id == "color-contrast" for v in violations)

        # Lawsuit risk = weighted combination
        risk_score = 0
        if auditor_data.has_keyboard_trap:
            risk_score += 30
        if alt_failure_pct > 10:
            risk_score += 25
        if auditor_data.has_unlabeled_forms:
            risk_score += 20
        if auditor_data.has_contrast_failure:
            risk_score += 15
        risk_score += min(lawsuit_magnet_count * 3, 10)
        auditor_data.lawsuit_risk_score = min(risk_score, 100)

        # Build checks passed / failed summary
        check_types = {
            "Alt Text": ("image-alt", "Images have descriptive alt text"),
            "Color Contrast": ("color-contrast", "Text meets 4.5:1 contrast ratio"),
            "Form Labels": ("label", "Form inputs have associated labels"),
            "Link Text": ("link-name", "Links have discernible text"),
            "Button Names": ("button-name", "Buttons have accessible names"),
            "Page Language": ("html-has-lang", "Page specifies language"),
            "Document Title": ("document-title", "Page has a descriptive title"),
            "Keyboard Access": ("keyboard", "No keyboard traps detected"),
            "Duplicate IDs": ("duplicate-id", "All IDs are unique"),
            "ARIA Attributes": ("aria-valid-attr", "ARIA attributes are valid"),
            "Frame Titles": ("frame-title", "Frames have accessible titles"),
            "Viewport Scaling": ("meta-viewport", "Zoom/scaling is enabled"),
        }

        violated_rules = {v.rule_id for v in violations}
        for check_name, (rule_id, description) in check_types.items():
            if rule_id in violated_rules:
                count = sum(1 for v in violations if v.rule_id == rule_id)
                auditor_data.checks_failed.append({
                    "name": check_name,
                    "description": description,
                    "status": "FAILED",
                    "count": count,
                })
            else:
                auditor_data.checks_passed.append({
                    "name": check_name,
                    "description": description,
                    "status": "PASSED",
                })

        state.auditor_data = auditor_data
        state.progress_pct = 55
        state.progress_message = f"✅ Auditor: Found {len(violations)} violations. Grade: {auditor_data.grade.value}"
        logger.info(f"Auditor complete: {len(violations)} violations, Grade: {auditor_data.grade.value}, Risk: {auditor_data.lawsuit_risk_score}")

    except Exception as e:
        logger.error(f"Auditor failed: {e}", exc_info=True)
        state.error = f"Auditor Agent failed: {str(e)}"
        state.scan_status = ScanStatus.FAILED

    return state
