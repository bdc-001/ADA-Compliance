<p align="center">
  <img src="https://img.shields.io/badge/WCAG_2.1-AA-blue?style=for-the-badge" alt="WCAG 2.1 AA">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Gemini_AI-4285F4?style=for-the-badge&logo=google&logoColor=white" alt="Gemini AI">
  <img src="https://img.shields.io/badge/License-MIT-green?style=for-the-badge" alt="MIT License">
</p>

# 🛡️ AccessShield

**AI-Powered ADA Compliance Scanner** — 4 autonomous agents scan, audit, fix, and report every ADA violation on your website. Know your risk in 30 seconds. Fix it in 30 minutes.

---

## 🎯 What It Does

AccessShield runs **4 specialized AI agents** in sequence to deliver a complete ADA compliance audit:

| Agent | Role | What It Does |
|-------|------|--------------|
| 🔍 **The Scout** | Navigation & Vision | Renders pages in a headless browser, handles dynamic content, captures screenshots, and extracts the full DOM |
| ⚖️ **The Auditor** | Compliance Logic | Runs 34 WCAG 2.1 AA rule checks, filters false positives, and calculates a weighted lawsuit risk score |
| 🔧 **The Engineer** | Remediation | Uses Gemini Vision AI to generate contextual code fixes — real alt-text descriptions, ARIA labels, and more |
| 📢 **The Closer** | Reporting & Persuasion | Translates technical violations into plain English and generates styled HTML compliance reports |

---

## ✨ Features

- **34 WCAG 2.1 AA Rule Checks** — images, forms, headings, ARIA, color contrast, keyboard navigation, and more
- **AI-Powered Alt Text** — Gemini AI generates real, contextual image descriptions (not just "image.jpg")
- **Lawsuit Risk Score** — weighted risk assessment based on violation severity and legal precedent
- **Compliance Grading** — A+ through F grades with detailed scoring breakdown
- **POUR Analysis** — Perceivable, Operable, Understandable, Robust violation breakdown
- **Auto-Remediation Code** — copy-paste JavaScript fixes for common violations
- **Plain English Reports** — "Your form is invisible to blind users" instead of "aria-label=null"
- **Light/Dark Theme** — toggle with localStorage persistence
- **Responsive Design** — works on desktop, tablet, and mobile
- **Export Options** — JSON fix exports and styled HTML reports

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+**
- **pip** (Python package manager)

### 1. Clone the repository

```bash
git clone https://github.com/bdc-001/ADA-Compliance.git
cd ADA-Compliance
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Install Playwright browsers

```bash
playwright install chromium
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and add your API key(s):

```env
# Required for AI-powered alt text generation
GEMINI_API_KEY=your-gemini-api-key-here

# Optional fallback
OPENAI_API_KEY=sk-your-openai-key-here
```

> 💡 Get a free Gemini API key at [aistudio.google.com](https://aistudio.google.com/apikey)

### 5. Run the application

```bash
python run.py
```

The app will start at **http://localhost:8000**

---

## 🏗️ Project Structure

```
ADA-Compliance/
├── backend/
│   ├── __init__.py            # Package init & version
│   ├── agent_scout.py         # Agent A — DOM extraction & screenshots
│   ├── agent_auditor.py       # Agent B — WCAG rule engine & scoring
│   ├── agent_engineer.py      # Agent C — Code fix generation & AI alt text
│   ├── agent_closer.py        # Agent D — Report generation & persuasion
│   ├── models.py              # Pydantic data models (shared state)
│   ├── orchestrator.py        # Agent pipeline orchestration
│   └── server.py              # FastAPI application & API endpoints
├── frontend/
│   ├── index.html             # Landing page (AccessShield UI)
│   ├── index.css              # Design system (light + dark themes)
│   └── app.js                 # Scan logic, results rendering, theme toggle
├── .env.example               # Environment variable template
├── .gitignore                 # Git ignore rules
├── requirements.txt           # Python dependencies
├── run.py                     # Application entry point
└── README.md                  # This file
```

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/scan/sync` | Start a synchronous scan (returns full results) |
| `POST` | `/api/scan` | Start an async scan (returns session ID) |
| `GET` | `/api/scan/{session_id}/status` | Check scan progress |
| `GET` | `/api/scan/{session_id}/result` | Get scan results |
| `GET` | `/api/report/{session_id}` | Get HTML report |

### Example Request

```bash
curl -X POST http://localhost:8000/api/scan/sync \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com", "tier": "free"}'
```

### Example Response

```json
{
  "session_id": "abc123",
  "target_url": "https://example.com",
  "grade": "C",
  "score": 58,
  "total_violations": 12,
  "critical_count": 3,
  "serious_count": 5,
  "lawsuit_risk_score": 67,
  "violations": [...],
  "fixes": [...],
  "report_html": "..."
}
```

---

## 🎨 Design System

AccessShield features a dual-theme design with a terminal-inspired aesthetic:

### Light Mode
- **Background:** `#F5F5F5` · **Cards:** `#FFFFFF` · **Text:** `#1A1A1A`
- **Primary Blue:** `#5B9FD8` · **CTA Blue:** `#0052CC`
- **Danger Red:** `#FF4444` · **Success Green:** `#10B981`

### Dark Mode
- **Background:** `#0F172E` · **Cards:** `#1E2D47` · **Text:** `#FFFFFF`
- **Primary Blue:** `#2563EB` · **Borders:** `#2D3E56`

### Typography
- **Headings & Code:** JetBrains Mono (monospace)
- **Body & Labels:** Inter (sans-serif)

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python, FastAPI, Uvicorn |
| **Browser Engine** | Playwright (Chromium) |
| **AI Provider** | Google Gemini 2.0 Flash (primary), OpenAI GPT-4o (fallback) |
| **Frontend** | Vanilla HTML, CSS, JavaScript |
| **Fonts** | JetBrains Mono, Inter (Google Fonts) |
| **Data Models** | Pydantic v2 |

---

## 📋 WCAG Rules Checked

AccessShield checks against **34 WCAG 2.1 AA** rules, including:

- `image-alt` — Images must have alt text
- `label` — Form elements must have labels
- `color-contrast` — Text must have sufficient contrast (4.5:1)
- `heading-order` — Headings must be in logical order
- `link-name` — Links must have discernible text
- `button-name` — Buttons must have accessible names
- `html-lang` — Page must have a lang attribute
- `document-title` — Page must have a title
- `aria-*` — ARIA attributes must be valid
- And 25 more...

---

## ⚠️ Known Limitations

- **Free Gemini API tier** has rate limits (~15 requests/minute) — the system gracefully falls back to rule-based fixes when rate-limited
- **Single page scanning** on the free tier — paid tiers support multi-page crawls
- **JavaScript-heavy SPAs** may require additional wait time for full rendering

---

## 📄 License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

---

<p align="center">
  <strong>AccessShield</strong> — Because accessibility isn't optional, it's the law.<br>
  <sub>Built with ❤️ for a more inclusive web.</sub>
</p>
