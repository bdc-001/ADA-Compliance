"""
Agent D: The Closer (Reporting & Persuasion)
=============================================
Role: The "Salesman." Communicates findings to humans.
Task: Synthesizes technical data into fear-based headlines,
      plain-English summaries, and professional reports.
Tools: Jinja2 Templates, HTML Report Generator.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime
from typing import Any

from backend.models import (
    CloserData,
    Grade,
    ScanState,
    ScanStatus,
    Violation,
    ViolationImpact,
)

logger = logging.getLogger("complianceguard.closer")


# ─── Scare Tactics & Headlines ───────────────────────────────────────────────

def _generate_headline(state: ScanState) -> str:
    """Generate a fear-based headline based on the most critical findings."""
    auditor = state.auditor_data
    violations = auditor.violations

    # Extract the domain name for personalization
    from urllib.parse import urlparse
    parsed = urlparse(state.target_url)
    domain = parsed.hostname or state.target_url
    domain_clean = domain.replace("www.", "")

    # Priority-based headline generation
    if auditor.has_keyboard_trap:
        return f"⚠️ {domain_clean}: Your site TRAPS disabled users. This is a Federal violation."

    if auditor.alt_text_failure_pct > 50:
        return f"⚠️ {domain_clean}: Over half your images are invisible to blind users."

    if auditor.alt_text_failure_pct > 10:
        img_count = sum(1 for v in violations if v.rule_id == "image-alt")
        return f"⚠️ {domain_clean}: {img_count} images are blank for blind users. You're exposed to a lawsuit."

    if auditor.has_unlabeled_forms:
        return f"⚠️ {domain_clean}: Your contact form is unusable for screen readers."

    if auditor.has_contrast_failure:
        return f"⚠️ {domain_clean}: Your text is invisible to millions of elderly users."

    if auditor.total_violations > 10:
        return f"⚠️ {domain_clean}: Your site violates {auditor.total_violations} Federal ADA rules."

    if auditor.total_violations > 0:
        return f"⚠️ {domain_clean}: We found {auditor.total_violations} accessibility issues on your site."

    return f"✅ {domain_clean}: Your site passed our accessibility scan!"


def _generate_subheadline(state: ScanState) -> str:
    """Generate a supporting subheadline."""
    auditor = state.auditor_data
    grade = auditor.grade

    if grade in (Grade.F, Grade.D_MINUS):
        return "Your site scored a failing grade. ADA lawsuits for sites like yours have increased 320% since 2018."
    elif grade == Grade.D:
        return "Your site needs significant improvements. Similar sites face an average $50,000 in settlement costs."
    elif grade == Grade.C:
        return "Your site has several issues that could attract plaintiff firms scanning for easy targets."
    elif grade == Grade.B:
        return "Your site is mostly compliant, but a few issues remain that should be addressed."
    elif grade in (Grade.A, Grade.A_PLUS):
        return "Your site shows strong accessibility practices. Keep it up!"
    return ""


def _generate_scare_points(state: ScanState) -> list[str]:
    """Generate fear-inducing bullet points for the report."""
    auditor = state.auditor_data
    points = []

    if auditor.has_keyboard_trap:
        points.append("🔴 CRITICAL: Users with motor disabilities get TRAPPED on your page and cannot navigate away.")

    if auditor.alt_text_failure_pct > 10:
        points.append(f"🔴 {auditor.alt_text_failure_pct:.0f}% of your images are completely invisible to blind users using screen readers.")

    if auditor.has_unlabeled_forms:
        form_count = sum(1 for v in auditor.violations if v.rule_id == "label")
        points.append(f"🔴 {form_count} form field(s) are unlabeled. Blind users hear 'edit text' but don't know what to type.")

    if auditor.has_contrast_failure:
        points.append("🟡 Your text doesn't meet the legal contrast ratio of 4.5:1. This affects ~8% of your visitors.")

    link_issues = sum(1 for v in auditor.violations if v.rule_id == "link-name")
    if link_issues > 0:
        points.append(f"🟡 {link_issues} link(s) have no text. Screen readers say 'link' without telling users where it goes.")

    button_issues = sum(1 for v in auditor.violations if v.rule_id == "button-name")
    if button_issues > 0:
        points.append(f"🟡 {button_issues} button(s) have no accessible name. Users can't tell what clicking does.")

    if any(v.rule_id == "frame-title" for v in auditor.violations):
        points.append("🟡 Your embedded content (video/maps) has no title. Blind users can't tell what it is.")

    if any(v.rule_id == "meta-viewport" for v in auditor.violations):
        points.append("🟡 You've disabled zoom on your site. Users with low vision can't enlarge text to read it.")

    if any(v.rule_id == "html-has-lang" for v in auditor.violations):
        points.append("🟡 Your page doesn't specify a language. Screen readers may mispronounce all text.")

    if not points:
        points.append("✅ No critical accessibility violations were detected. Great work!")

    return points


def _translate_violation_to_plain_english(violation: Violation) -> dict[str, str]:
    """
    Translate a technical violation into plain English.
    Input: "frame-title-unique" -> "Your video player is missing a title."
    """
    translations = {
        "image-alt": {
            "tech": f"Image element at `{violation.selector}` is missing alt attribute",
            "human": "A blind user's screen reader will skip this image entirely. They have no idea what it shows.",
            "legal": "This is the #1 reason sites get sued. ADA plaintiff firms scan for this automatically.",
        },
        "color-contrast": {
            "tech": f"Element at `{violation.selector}` fails WCAG 2.1 contrast ratio requirements",
            "human": "Your text color is too similar to the background. Elderly users and people with low vision cannot read it.",
            "legal": "Contrast failures affect ~8% of all web users. This is a provable discrimination claim.",
        },
        "label": {
            "tech": f"Form input at `{violation.selector}` has no associated label",
            "human": "A blind user hears 'edit text' but has no idea if they should type their name, email, or phone number.",
            "legal": "Unlabeled forms on 'Contact Us' pages are a favorite target for serial ADA plaintiffs.",
        },
        "link-name": {
            "tech": f"Link at `{violation.selector}` has no discernible text content",
            "human": "Screen readers say 'link' without telling the user where it goes. It's like a door with no sign.",
            "legal": "Empty links are easily detectable by automated scanning bots used by plaintiff law firms.",
        },
        "button-name": {
            "tech": f"Button at `{violation.selector}` has no accessible name",
            "human": "A blind user finds a button but doesn't know what it does. They won't click it.",
            "legal": "If this button is on your checkout or contact form, you're blocking business from disabled users.",
        },
        "keyboard": {
            "tech": f"Element at `{violation.selector}` creates a keyboard trap",
            "human": "Users who can't use a mouse get STUCK on this element. They literally cannot leave.",
            "legal": "Keyboard traps are considered the most severe accessibility violation in legal proceedings.",
        },
        "html-has-lang": {
            "tech": "HTML element is missing the lang attribute",
            "human": "Screen readers don't know what language your page is in, so they may mispronounce everything.",
            "legal": "A simple fix that takes 5 seconds. Not fixing it shows negligence.",
        },
        "document-title": {
            "tech": "Page is missing a <title> element",
            "human": "Users don't know what page they're on. Their browser tab shows nothing useful.",
            "legal": "Every page must have a clear, descriptive title under WCAG guidelines.",
        },
        "duplicate-id": {
            "tech": f"Duplicate ID found: `{violation.selector}`",
            "human": "Multiple elements share the same ID. Screen readers get confused about which one to target.",
            "legal": "Parsing errors violate WCAG 4.1.1 and indicate poor code quality.",
        },
        "duplicate-id-active": {
            "tech": f"Duplicate ID on active element: `{violation.selector}`",
            "human": "Multiple interactive elements share the same ID. Screen readers may skip some of them entirely.",
            "legal": "When focusable elements share IDs, disabled users cannot reliably interact with your page.",
        },
        "frame-title": {
            "tech": f"Frame/iframe at `{violation.selector}` is missing a title",
            "human": "A blind user encounters an embedded frame but doesn't know if it's a video, map, or form.",
            "legal": "iframe titles are required under WCAG 2.4.1. They're easy to add and hard to dispute.",
        },
        "meta-viewport": {
            "tech": "Viewport meta tag disables user scaling",
            "human": "Users with low vision cannot zoom in to read your text. The site forces them to squint.",
            "legal": "Disabling zoom violates WCAG 1.4.4 and is easily provable from your source code.",
        },
        "aria-hidden-focus": {
            "tech": f"Element at `{violation.selector}` is aria-hidden but contains focusable children",
            "human": "Hidden elements can still catch keyboard focus, creating a confusing experience for screen reader users.",
            "legal": "Focus management issues indicate systemic accessibility problems.",
        },
    }

    rule_id = violation.rule_id
    if rule_id in translations:
        return translations[rule_id]

    # Generic translation
    return {
        "tech": f"{violation.type} at `{violation.selector}`",
        "human": violation.failure_summary or f"This element has an accessibility issue: {violation.description}",
        "legal": "This violates WCAG 2.1 AA guidelines and could be cited in an ADA complaint.",
    }


# ─── Report HTML Generation ─────────────────────────────────────────────────

def _generate_report_html(state: ScanState) -> str:
    """Generate the full HTML report using inline templates."""
    auditor = state.auditor_data
    engineer = state.engineer_data
    closer = state.closer_data

    # Build violations table rows
    violation_rows = ""
    for i, v in enumerate(auditor.violations):
        impact_color = {
            "critical": "#ef4444",
            "serious": "#f97316",
            "moderate": "#eab308",
            "minor": "#6b7280",
        }.get(v.impact.value, "#6b7280")

        impact_badge = f'<span style="background:{impact_color};color:white;padding:2px 8px;border-radius:12px;font-size:12px;font-weight:600;">{v.impact.value.upper()}</span>'
        magnet_badge = ' <span style="background:#dc2626;color:white;padding:2px 6px;border-radius:4px;font-size:10px;">⚠️ LAWSUIT MAGNET</span>' if v.is_lawsuit_magnet else ""

        # Get fix if available
        fix_code = ""
        if i < len(engineer.fixes):
            fix = engineer.fixes[i]
            fix_code = f'<div style="background:#1e293b;color:#a5f3fc;padding:8px 12px;border-radius:6px;font-family:monospace;font-size:11px;margin-top:8px;overflow-x:auto;white-space:pre-wrap;"><code>{_html_escape(fix.suggested_code[:300])}</code></div>'

        translation = _translate_violation_to_plain_english(v)

        violation_rows += f"""
        <div style="border:1px solid #e2e8f0;border-left:4px solid {impact_color};border-radius:8px;padding:16px;margin-bottom:12px;background:white;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <strong style="font-size:15px;color:#1e293b;">{v.type}</strong>
                <div>{impact_badge}{magnet_badge}</div>
            </div>
            <div style="color:#64748b;font-size:13px;margin-bottom:6px;font-family:monospace;background:#f8fafc;padding:4px 8px;border-radius:4px;">
                {_html_escape(v.selector)}
            </div>
            <div style="margin:8px 0;">
                <div style="color:#dc2626;font-size:13px;margin-bottom:4px;">
                    <strong>🎯 What this means:</strong> {translation['human']}
                </div>
                <div style="color:#9333ea;font-size:12px;">
                    <strong>⚖️ Legal risk:</strong> {translation['legal']}
                </div>
            </div>
            <div style="color:#475569;font-size:12px;margin-top:4px;">
                <strong>How to fix:</strong> {v.help_text}
            </div>
            {fix_code}
        </div>
        """

    # Build checks summary
    checks_html = ""
    for check in auditor.checks_failed:
        checks_html += f'<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid #fecaca;"><span style="color:#dc2626;font-size:18px;">✗</span><span style="color:#dc2626;font-weight:600;">{check["name"]}</span><span style="color:#9ca3af;font-size:13px;">({check.get("count", 0)} issue{"s" if check.get("count", 0) != 1 else ""})</span></div>'

    for check in auditor.checks_passed:
        checks_html += f'<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid #d1fae5;"><span style="color:#16a34a;font-size:18px;">✓</span><span style="color:#16a34a;font-weight:600;">{check["name"]}</span></div>'

    # Grade color
    grade_colors = {
        "A+": "#16a34a", "A": "#22c55e", "B": "#84cc16",
        "C": "#eab308", "D": "#f97316", "D-": "#ef4444", "F": "#dc2626",
    }
    grade_color = grade_colors.get(auditor.grade.value, "#dc2626")

    # Scare points
    scare_html = ""
    for point in closer.scare_points:
        scare_html += f'<li style="margin-bottom:8px;font-size:14px;line-height:1.5;">{point}</li>'

    # POUR breakdown
    pour_items = [
        ("Perceivable", auditor.perceivable_issues, "Can users see/hear content?"),
        ("Operable", auditor.operable_issues, "Can users navigate the interface?"),
        ("Understandable", auditor.understandable_issues, "Is the operation clear?"),
        ("Robust", auditor.robust_issues, "Does it work with assistive tech?"),
    ]
    pour_html = ""
    for name, count, desc in pour_items:
        bar_pct = min((count / max(auditor.total_violations, 1)) * 100, 100) if auditor.total_violations > 0 else 0
        pour_color = "#16a34a" if count == 0 else ("#f97316" if count <= 2 else "#dc2626")
        pour_html += f"""
        <div style="margin-bottom:12px;">
            <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                <span style="font-weight:600;font-size:14px;">{name}</span>
                <span style="color:{pour_color};font-weight:700;">{count} issue{"s" if count != 1 else ""}</span>
            </div>
            <div style="color:#94a3b8;font-size:12px;margin-bottom:4px;">{desc}</div>
            <div style="background:#e2e8f0;border-radius:4px;height:8px;overflow:hidden;">
                <div style="background:{pour_color};height:100%;width:{bar_pct}%;border-radius:4px;transition:width 0.3s;"></div>
            </div>
        </div>"""

    now = datetime.utcnow().strftime("%B %d, %Y at %H:%M UTC")

    report_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ADA Compliance Report - {_html_escape(state.target_url)}</title>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap');
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif; background: #f8fafc; color: #1e293b; line-height: 1.6; }}
        .container {{ max-width: 900px; margin: 0 auto; padding: 24px; }}
        @media print {{
            body {{ background: white; }}
            .container {{ padding: 0; }}
            .no-print {{ display: none !important; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <div style="background:linear-gradient(135deg, #0f172a 0%, #1e293b 50%, #334155 100%);border-radius:16px;padding:32px;margin-bottom:24px;color:white;">
            <div style="display:flex;align-items:center;gap:12px;margin-bottom:16px;">
                <div style="width:48px;height:48px;background:linear-gradient(135deg, #3b82f6, #8b5cf6);border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:24px;">🛡️</div>
                <div>
                    <h1 style="font-size:24px;font-weight:800;letter-spacing:-0.5px;">ComplianceGuard</h1>
                    <p style="font-size:13px;color:#94a3b8;">ADA Compliance Audit Report</p>
                </div>
            </div>
            <div style="background:rgba(255,255,255,0.1);border-radius:12px;padding:16px;margin-bottom:16px;">
                <p style="font-size:14px;color:#cbd5e1;margin-bottom:4px;">Scanned URL</p>
                <p style="font-size:18px;font-weight:600;word-break:break-all;">{_html_escape(state.target_url)}</p>
            </div>
            <div style="display:flex;gap:16px;flex-wrap:wrap;">
                <div style="background:rgba(255,255,255,0.1);border-radius:8px;padding:12px 16px;flex:1;min-width:120px;">
                    <p style="font-size:12px;color:#94a3b8;">Session</p>
                    <p style="font-size:14px;font-weight:600;">{state.session_id}</p>
                </div>
                <div style="background:rgba(255,255,255,0.1);border-radius:8px;padding:12px 16px;flex:1;min-width:120px;">
                    <p style="font-size:12px;color:#94a3b8;">Date</p>
                    <p style="font-size:14px;font-weight:600;">{now}</p>
                </div>
                <div style="background:rgba(255,255,255,0.1);border-radius:8px;padding:12px 16px;flex:1;min-width:120px;">
                    <p style="font-size:12px;color:#94a3b8;">Standard</p>
                    <p style="font-size:14px;font-weight:600;">WCAG 2.1 AA</p>
                </div>
            </div>
        </div>

        <!-- Score Card -->
        <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px;margin-bottom:24px;">
            <div style="background:white;border-radius:16px;padding:24px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.1);border:2px solid {grade_color}20;">
                <p style="font-size:13px;color:#94a3b8;margin-bottom:8px;font-weight:500;">COMPLIANCE GRADE</p>
                <p style="font-size:64px;font-weight:900;color:{grade_color};line-height:1;">{auditor.grade.value}</p>
                <p style="font-size:12px;color:#94a3b8;margin-top:4px;">Score: {auditor.weighted_score}/100</p>
            </div>
            <div style="background:white;border-radius:16px;padding:24px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
                <p style="font-size:13px;color:#94a3b8;margin-bottom:8px;font-weight:500;">VIOLATIONS FOUND</p>
                <p style="font-size:64px;font-weight:900;color:#ef4444;line-height:1;">{auditor.total_violations}</p>
                <p style="font-size:12px;color:#94a3b8;margin-top:4px;">{auditor.critical_count} critical, {auditor.serious_count} serious</p>
            </div>
            <div style="background:white;border-radius:16px;padding:24px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
                <p style="font-size:13px;color:#94a3b8;margin-bottom:8px;font-weight:500;">LAWSUIT RISK</p>
                <p style="font-size:64px;font-weight:900;color:{'#dc2626' if auditor.lawsuit_risk_score >= 50 else '#f97316' if auditor.lawsuit_risk_score >= 25 else '#16a34a'};line-height:1;">{auditor.lawsuit_risk_score}%</p>
                <p style="font-size:12px;color:#94a3b8;margin-top:4px;">{'HIGH RISK' if auditor.lawsuit_risk_score >= 50 else 'MODERATE' if auditor.lawsuit_risk_score >= 25 else 'LOW RISK'}</p>
            </div>
        </div>

        <!-- Headline -->
        <div style="background:{'#fef2f2' if auditor.grade.value in ('F','D-','D') else '#fffbeb' if auditor.grade.value == 'C' else '#f0fdf4'};border-radius:16px;padding:24px;margin-bottom:24px;border:1px solid {'#fecaca' if auditor.grade.value in ('F','D-','D') else '#fde68a' if auditor.grade.value == 'C' else '#bbf7d0'};">
            <h2 style="font-size:20px;font-weight:700;color:#1e293b;margin-bottom:8px;">{closer.generated_headline}</h2>
            <p style="color:#64748b;font-size:14px;">{closer.generated_subheadline}</p>
            <ul style="margin-top:16px;padding-left:20px;list-style:none;">
                {scare_html}
            </ul>
        </div>

        <!-- Quick Checks -->
        <div style="background:white;border-radius:16px;padding:24px;margin-bottom:24px;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
            <h3 style="font-size:18px;font-weight:700;margin-bottom:16px;color:#1e293b;">📋 Compliance Checklist</h3>
            {checks_html}
        </div>

        <!-- POUR Breakdown -->
        <div style="background:white;border-radius:16px;padding:24px;margin-bottom:24px;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
            <h3 style="font-size:18px;font-weight:700;margin-bottom:16px;color:#1e293b;">🏛️ WCAG Pillars (POUR) Breakdown</h3>
            {pour_html}
        </div>

        <!-- Page Stats -->
        <div style="background:white;border-radius:16px;padding:24px;margin-bottom:24px;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
            <h3 style="font-size:18px;font-weight:700;margin-bottom:16px;color:#1e293b;">📊 Page Statistics</h3>
            <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(140px, 1fr));gap:12px;">
                <div style="background:#f8fafc;border-radius:8px;padding:12px;text-align:center;">
                    <div style="font-size:24px;font-weight:700;color:#3b82f6;">{state.scout_data.images_found}</div>
                    <div style="font-size:12px;color:#94a3b8;">Images</div>
                </div>
                <div style="background:#f8fafc;border-radius:8px;padding:12px;text-align:center;">
                    <div style="font-size:24px;font-weight:700;color:#8b5cf6;">{state.scout_data.forms_found}</div>
                    <div style="font-size:12px;color:#94a3b8;">Forms</div>
                </div>
                <div style="background:#f8fafc;border-radius:8px;padding:12px;text-align:center;">
                    <div style="font-size:24px;font-weight:700;color:#06b6d4;">{state.scout_data.links_found}</div>
                    <div style="font-size:12px;color:#94a3b8;">Links</div>
                </div>
                <div style="background:#f8fafc;border-radius:8px;padding:12px;text-align:center;">
                    <div style="font-size:24px;font-weight:700;color:#14b8a6;">{state.scout_data.buttons_found}</div>
                    <div style="font-size:12px;color:#94a3b8;">Buttons</div>
                </div>
                <div style="background:#f8fafc;border-radius:8px;padding:12px;text-align:center;">
                    <div style="font-size:24px;font-weight:700;color:#f59e0b;">{state.scout_data.load_time_ms:.0f}ms</div>
                    <div style="font-size:12px;color:#94a3b8;">Load Time</div>
                </div>
            </div>
        </div>

        <!-- Detailed Violations -->
        <div style="margin-bottom:24px;">
            <h3 style="font-size:18px;font-weight:700;margin-bottom:16px;color:#1e293b;">🔍 Detailed Violation Report ({auditor.total_violations} Issues)</h3>
            {violation_rows if violation_rows else '<div style="background:#f0fdf4;border-radius:12px;padding:24px;text-align:center;color:#16a34a;font-weight:600;">No violations found! Your site is compliant. 🎉</div>'}
        </div>

        <!-- Auto-Fix Summary -->
        <div style="background:linear-gradient(135deg, #0f172a, #1e293b);border-radius:16px;padding:24px;margin-bottom:24px;color:white;">
            <h3 style="font-size:18px;font-weight:700;margin-bottom:12px;">🔧 Auto-Remediation Summary</h3>
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;">
                <div style="background:rgba(255,255,255,0.1);border-radius:8px;padding:12px;text-align:center;">
                    <div style="font-size:28px;font-weight:700;color:#34d399;">{state.engineer_data.auto_fixable}</div>
                    <div style="font-size:12px;color:#94a3b8;">Auto-Fixable</div>
                </div>
                <div style="background:rgba(255,255,255,0.1);border-radius:8px;padding:12px;text-align:center;">
                    <div style="font-size:28px;font-weight:700;color:#fbbf24;">{state.engineer_data.manual_review_needed}</div>
                    <div style="font-size:12px;color:#94a3b8;">Need Review</div>
                </div>
                <div style="background:rgba(255,255,255,0.1);border-radius:8px;padding:12px;text-align:center;">
                    <div style="font-size:28px;font-weight:700;color:#60a5fa;">{state.engineer_data.total_fixes}</div>
                    <div style="font-size:12px;color:#94a3b8;">Total Fixes</div>
                </div>
            </div>
        </div>

        <!-- Footer -->
        <div style="text-align:center;padding:24px;color:#94a3b8;font-size:12px;">
            <p>Generated by <strong>ComplianceGuard</strong> | Multi-Agent ADA Compliance System</p>
            <p>This report checks against WCAG 2.1 Level AA standards.</p>
            <p style="margin-top:8px;">Report ID: {state.session_id} | {now}</p>
        </div>
    </div>
</body>
</html>"""

    return report_html


def _html_escape(text: str) -> str:
    """Escape HTML special characters."""
    return (text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;"))


async def run_closer(state: ScanState) -> ScanState:
    """
    Agent D: The Closer
    - Generates fear-based headlines
    - Translates violations to plain English
    - Creates professional HTML report
    - Produces scare points for marketing
    """
    state.scan_status = ScanStatus.CLOSING
    state.progress_pct = 85
    state.progress_message = "📝 Closer: Generating compliance report..."
    logger.info("Closer starting report generation")

    closer_data = CloserData()

    try:
        # Generate headline and subheadline
        state.progress_message = "✍️ Closer: Writing executive summary..."
        closer_data.generated_headline = _generate_headline(state)
        closer_data.generated_subheadline = _generate_subheadline(state)

        # Generate scare points
        closer_data.scare_points = _generate_scare_points(state)

        # Translate each violation to plain English
        state.progress_message = "🔤 Closer: Translating violations to plain English..."
        state.progress_pct = 88
        plain_english = []
        for violation in state.auditor_data.violations:
            translation = _translate_violation_to_plain_english(violation)
            plain_english.append(translation)
        closer_data.plain_english_summary = plain_english

        # Attach closer data to state first so report generation can use it
        state.closer_data = closer_data

        # Generate HTML report
        state.progress_message = "📄 Closer: Building professional report..."
        state.progress_pct = 92
        report_html = _generate_report_html(state)
        closer_data.report_html = report_html

        # Save report to file
        reports_dir = os.getenv("REPORTS_DIR", "./reports")
        os.makedirs(reports_dir, exist_ok=True)
        report_path = os.path.join(reports_dir, f"{state.session_id}_report.html")
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report_html)

        closer_data.pdf_path = report_path
        closer_data.pdf_url = f"/reports/{state.session_id}_report.html"

        state.closer_data = closer_data
        state.progress_pct = 100
        state.progress_message = "✅ Scan complete! Report ready."
        state.scan_status = ScanStatus.COMPLETE
        state.completed_at = datetime.utcnow()
        logger.info(f"Closer complete: Report saved to {report_path}")

    except Exception as e:
        logger.error(f"Closer failed: {e}", exc_info=True)
        state.error = f"Closer Agent failed: {str(e)}"
        state.scan_status = ScanStatus.FAILED

    return state
