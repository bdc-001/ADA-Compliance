/**
 * AccessShield — Frontend Application (Light Mode)
 * ==================================================
 * Handles scanning, progress animation, results rendering.
 */

const API_BASE = window.location.origin;

// ─── Scan ────────────────────────────────────────────────────────────────────

async function startScan() {
    const urlInput = document.getElementById('urlInput');
    const scanBtn = document.getElementById('scanBtn');
    let url = urlInput.value.trim();

    if (!url) {
        urlInput.classList.add('error');
        urlInput.focus();
        setTimeout(() => urlInput.classList.remove('error'), 2000);
        return;
    }

    if (!url.startsWith('http://') && !url.startsWith('https://')) {
        url = 'https://' + url;
    }

    scanBtn.disabled = true;
    scanBtn.textContent = 'Scanning...';

    // Switch views
    document.getElementById('hero').style.display = 'none';
    document.getElementById('resultsSection').style.display = 'none';
    const progressSection = document.getElementById('scanProgressSection');
    progressSection.style.display = 'block';
    document.getElementById('progressUrl').textContent = url;
    window.scrollTo({ top: 0, behavior: 'smooth' });
    resetPipeline();

    try {
        const res = await fetch(`${API_BASE}/api/scan/sync`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url, tier: 'free' })
        });

        if (!res.ok) throw new Error(`Server error: ${res.status}`);

        const data = await res.json();
        await animatePipeline();
        displayResults(data);

    } catch (err) {
        console.error('Scan error:', err);
        alert(`Scan failed: ${err.message}\n\nMake sure the backend is running at ${API_BASE}`);
        resetToHero();
    }
}

// ─── Pipeline Animation ──────────────────────────────────────────────────────

function resetPipeline() {
    for (let i = 0; i < 4; i++) {
        const step = document.getElementById(`pStep${i}`);
        step.className = 'pipeline-step' + (i === 0 ? ' active' : '');
        const status = step.querySelector('.pipeline-status');
        status.innerHTML = i === 0
            ? '<div class="mini-spinner"></div>'
            : '<span class="status-waiting">Waiting</span>';
    }
    document.querySelectorAll('.pipeline-connector').forEach(c => c.className = 'pipeline-connector');
    updateProgress(0, 'Initializing...');
}

async function animatePipeline() {
    const msgs = [
        'Scout: Rendering page & capturing DOM...',
        'Auditor: Analyzing WCAG 2.1 AA compliance...',
        'Engineer: Generating code fixes...',
        'Closer: Building compliance report...'
    ];
    const connectors = document.querySelectorAll('.pipeline-connector');

    for (let i = 0; i < 4; i++) {
        const step = document.getElementById(`pStep${i}`);
        step.className = 'pipeline-step active';
        step.querySelector('.pipeline-status').innerHTML = '<div class="mini-spinner"></div>';
        if (i > 0) connectors[i - 1].classList.add('done');
        updateProgress(25 * (i + 1), msgs[i]);
        await sleep(700);

        step.className = 'pipeline-step complete';
        step.querySelector('.pipeline-status').innerHTML = '<span class="status-done">✓</span>';
        await sleep(200);
    }
    updateProgress(100, 'Scan complete');
    await sleep(400);
}

function updateProgress(pct, msg) {
    document.getElementById('progressBarFill').style.width = pct + '%';
    document.getElementById('progressPct').textContent = pct + '%';
    document.getElementById('progressMsg').textContent = msg;
}

// ─── Results ─────────────────────────────────────────────────────────────────

function displayResults(data) {
    document.getElementById('scanProgressSection').style.display = 'none';
    const section = document.getElementById('resultsSection');
    section.style.display = 'block';
    section.scrollIntoView({ behavior: 'smooth', block: 'start' });

    // URL
    document.getElementById('resultUrl').textContent = data.target_url;

    // Grade
    const gradeEl = document.getElementById('gradeValue');
    gradeEl.textContent = data.grade || '—';
    const gradeColors = {
        'A+': '#10B981', 'A': '#22c55e', 'B': '#84cc16',
        'C': '#ca8a04', 'D': '#ea580c', 'D-': '#dc2626', 'F': '#dc2626'
    };
    gradeEl.style.color = gradeColors[data.grade] || '#dc2626';
    document.getElementById('scoreSub').textContent = `Score: ${data.score}/100`;

    // Violations
    document.getElementById('violationsValue').textContent = data.total_violations || 0;
    const critCount = data.critical_count || 0;
    const seriousCount = data.serious_count || 0;
    document.getElementById('violationsSub').textContent =
        `${critCount} critical, ${seriousCount} serious`;

    // Risk
    const risk = data.lawsuit_risk_score || 0;
    const riskEl = document.getElementById('riskValue');
    riskEl.textContent = risk + '%';
    riskEl.style.color = risk >= 50 ? '#dc2626' : risk >= 25 ? '#ea580c' : '#10B981';
    document.getElementById('riskSub').textContent =
        risk >= 50 ? 'HIGH RISK' : risk >= 25 ? 'MODERATE' : 'LOW RISK';

    // Headline banner
    const banner = document.getElementById('resultHeadline');
    const headEl = document.getElementById('headlineText');
    const subHeadEl = document.getElementById('subheadlineText');
    headEl.textContent = data.headline || '';
    subHeadEl.textContent = data.subheadline || '';

    if (data.grade === 'A+' || data.grade === 'A') {
        banner.style.borderColor = 'rgba(16,185,129,0.3)';
        headEl.style.color = '#10B981';
    } else if (data.grade === 'B') {
        banner.style.borderColor = 'rgba(132,204,22,0.3)';
        headEl.style.color = '#65a30d';
    } else {
        banner.style.borderColor = 'rgba(255,68,68,0.2)';
        headEl.style.color = '#dc2626';
    }

    // Scare Points
    const scareList = document.getElementById('scarePointsList');
    scareList.innerHTML = '';
    (data.scare_points || []).forEach(point => {
        const li = document.createElement('li');
        li.textContent = point;
        scareList.appendChild(li);
    });

    // Checks
    const checksList = document.getElementById('checksList');
    checksList.innerHTML = '';
    (data.checks_failed || []).forEach(c => {
        checksList.innerHTML += `<div class="check-item"><span class="check-failed">✗</span><span class="check-failed">${esc(c.name)}</span><span class="check-count">${c.count || 0} issue${c.count !== 1 ? 's' : ''}</span></div>`;
    });
    (data.checks_passed || []).forEach(c => {
        checksList.innerHTML += `<div class="check-item"><span class="check-passed">✓</span><span class="check-passed">${esc(c.name)}</span></div>`;
    });

    // POUR
    const pourGrid = document.getElementById('pourGrid');
    pourGrid.innerHTML = '';
    const pourItems = [
        { name: 'Perceivable', count: data.perceivable_issues || 0, desc: 'Can users see/hear content?' },
        { name: 'Operable', count: data.operable_issues || 0, desc: 'Can users navigate the interface?' },
        { name: 'Understandable', count: data.understandable_issues || 0, desc: 'Is the operation clear?' },
        { name: 'Robust', count: data.robust_issues || 0, desc: 'Does it work with assistive tech?' },
    ];
    const totalV = data.total_violations || 1;
    pourItems.forEach(item => {
        const pct = Math.min((item.count / totalV) * 100, 100);
        const color = item.count === 0 ? '#10B981' : item.count <= 2 ? '#F59E0B' : '#ef4444';
        pourGrid.innerHTML += `
            <div class="pour-item">
                <div class="pour-header">
                    <span class="pour-name">${item.name}</span>
                    <span class="pour-count" style="color:${color}">${item.count}</span>
                </div>
                <div class="pour-desc">${item.desc}</div>
                <div class="pour-bar"><div class="pour-bar-fill" style="width:${pct}%;background:${color}"></div></div>
            </div>`;
    });

    // Violations
    const vc = document.getElementById('violationsContainer');
    vc.innerHTML = '';
    if (data.violations && data.violations.length > 0) {
        data.violations.forEach((v, i) => {
            const fix = data.fixes && data.fixes[i] ? data.fixes[i] : null;
            const fixHtml = fix ? `<div class="violation-code">${esc(fix.suggested_code || '').substring(0, 300)}</div>` : '';
            const magnetBadge = v.is_lawsuit_magnet ? '<span class="magnet-badge">LAWSUIT MAGNET</span>' : '';
            const t = data.plain_english_summary && data.plain_english_summary[i] ? data.plain_english_summary[i] : {};

            vc.innerHTML += `
                <div class="violation-item impact-${v.impact}">
                    <div class="violation-header">
                        <span class="violation-type">${esc(v.type || v.rule_id)}</span>
                        <div class="violation-badges">
                            <span class="impact-badge ${v.impact}">${(v.impact || '').toUpperCase()}</span>
                            ${magnetBadge}
                        </div>
                    </div>
                    <div class="violation-selector">${esc(v.selector)}</div>
                    ${t.human ? `<div class="violation-meaning"><strong>What this means:</strong> ${esc(t.human)}</div>` : ''}
                    ${t.legal ? `<div class="violation-legal"><strong>Legal risk:</strong> ${esc(t.legal)}</div>` : ''}
                    <div class="violation-fix"><strong>How to fix:</strong> ${esc(v.help_text || '')}</div>
                    ${fixHtml}
                </div>`;
        });
    } else {
        vc.innerHTML = `
            <div style="text-align:center;padding:36px;background:rgba(16,185,129,0.04);border-radius:12px;border:1px solid rgba(16,185,129,0.15);">
                <div style="font-size:40px;margin-bottom:10px;">✓</div>
                <div style="font-family:var(--font-mono);font-size:18px;font-weight:700;color:#10B981;">No Violations Found</div>
                <div style="color:#888;margin-top:6px;font-size:13px;">Your site passed all WCAG 2.1 AA checks.</div>
            </div>`;
    }

    window.__scanData = data;
}

// ─── Actions ─────────────────────────────────────────────────────────────────

function viewFullReport() {
    if (window.__scanData && window.__scanData.report_html) {
        const w = window.open('', '_blank');
        w.document.write(window.__scanData.report_html);
        w.document.close();
    } else {
        alert('No full report available for this scan.');
    }
}

function downloadFixes() {
    if (!window.__scanData || !window.__scanData.fixes) {
        alert('No fix data available.');
        return;
    }
    const payload = {
        session_id: window.__scanData.session_id,
        url: window.__scanData.target_url,
        grade: window.__scanData.grade,
        total_fixes: window.__scanData.fixes.length,
        fixes: window.__scanData.fixes
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `accessshield-fixes-${window.__scanData.session_id || 'export'}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
}

function startNewScan() {
    resetToHero();
    document.getElementById('urlInput').value = '';
    setTimeout(() => document.getElementById('urlInput').focus(), 300);
}

function resetToHero() {
    document.getElementById('scanProgressSection').style.display = 'none';
    document.getElementById('resultsSection').style.display = 'none';
    document.getElementById('hero').style.display = 'flex';
    const scanBtn = document.getElementById('scanBtn');
    scanBtn.disabled = false;
    scanBtn.textContent = 'Scan Now';
}

// ─── Utilities ───────────────────────────────────────────────────────────────

function esc(text) {
    const d = document.createElement('div');
    d.textContent = text || '';
    return d.innerHTML;
}
function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

// ─── Theme Toggle ────────────────────────────────────────────────────────────

function initTheme() {
    const saved = localStorage.getItem('accessshield-theme');
    if (saved === 'dark') {
        document.documentElement.setAttribute('data-theme', 'dark');
    } else {
        document.documentElement.removeAttribute('data-theme');
    }
}

function toggleTheme() {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    if (isDark) {
        document.documentElement.removeAttribute('data-theme');
        localStorage.setItem('accessshield-theme', 'light');
    } else {
        document.documentElement.setAttribute('data-theme', 'dark');
        localStorage.setItem('accessshield-theme', 'dark');
    }
}

// Apply theme ASAP (before DOMContentLoaded to prevent flash)
initTheme();

// ─── Init ────────────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    // Enter key
    const urlInput = document.getElementById('urlInput');
    if (urlInput) {
        urlInput.addEventListener('keydown', e => { if (e.key === 'Enter') startScan(); });
    }

    // Hamburger toggle
    const hamburger = document.getElementById('hamburgerBtn');
    const navLinks = document.getElementById('navLinks');
    if (hamburger && navLinks) {
        hamburger.addEventListener('click', () => navLinks.classList.toggle('open'));
    }

    // Theme toggle
    const themeToggle = document.getElementById('themeToggle');
    if (themeToggle) {
        themeToggle.addEventListener('click', toggleTheme);
    }

    // Smooth scroll for nav links
    document.querySelectorAll('.nav-link[href^="#"]').forEach(link => {
        link.addEventListener('click', () => {
            if (navLinks.classList.contains('open')) navLinks.classList.remove('open');
        });
    });
});

