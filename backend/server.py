"""
ComplianceGuard - FastAPI Server
=================================
Main API server with endpoints for scanning, progress tracking, and reports.
"""
from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from backend.models import (
    ScanRequest,
    ScanResultResponse,
    ScanProgressResponse,
    ScanState,
    ScanStatus,
)
from backend.orchestrator import get_all_scans, get_scan_state, run_audit

# Load environment
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-30s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("complianceguard.api")

# Create directories
os.makedirs("./screenshots", exist_ok=True)
os.makedirs("./reports", exist_ok=True)

# ─── FastAPI App ──────────────────────────────────────────────────────────────

app = FastAPI(
    title="ComplianceGuard API",
    description="Multi-Agent ADA Compliance Scanning System",
    version="2.0.0",
)

# CORS - allow frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files
if Path("./frontend").exists():
    app.mount("/static", StaticFiles(directory="./frontend"), name="frontend")

if Path("./reports").exists():
    app.mount("/reports", StaticFiles(directory="./reports"), name="reports")


# ─── API Endpoints ───────────────────────────────────────────────────────────

@app.get("/")
async def root():
    """Serve the frontend."""
    frontend_path = Path("./frontend/index.html")
    if frontend_path.exists():
        return FileResponse(str(frontend_path))
    return {"message": "ComplianceGuard API v2.0", "docs": "/docs"}


@app.post("/api/scan")
async def start_scan(request: ScanRequest, background_tasks: BackgroundTasks):
    """
    Start a new ADA compliance scan.
    Returns immediately with a session_id for progress tracking.
    """
    url = request.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")

    # Normalize
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    # Create initial state
    state = ScanState(target_url=url, scan_tier=request.tier)

    # Run audit in background
    background_tasks.add_task(_run_audit_background, url, request.tier, state.session_id)

    logger.info(f"Scan initiated: {state.session_id} -> {url}")

    return {
        "session_id": state.session_id,
        "status": "pending",
        "message": f"Scan initiated for {url}",
    }


async def _run_audit_background(url: str, tier: str, session_id: str):
    """Background task to run the full audit pipeline."""
    try:
        await run_audit(url, tier)
    except Exception as e:
        logger.error(f"Background audit failed: {e}", exc_info=True)


@app.post("/api/scan/sync")
async def start_scan_sync(request: ScanRequest):
    """
    Run a scan synchronously (waits for completion).
    Good for testing, not recommended for production.
    """
    url = request.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    state = await run_audit(url, request.tier)

    return _state_to_response(state)


@app.get("/api/scan/{session_id}/progress")
async def get_progress(session_id: str):
    """Get the current progress of a scan."""
    state = get_scan_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Scan not found")

    return ScanProgressResponse(
        session_id=state.session_id,
        status=state.scan_status,
        progress_pct=state.progress_pct,
        progress_message=state.progress_message,
    )


@app.get("/api/scan/{session_id}/result")
async def get_result(session_id: str):
    """Get the full result of a completed scan."""
    state = get_scan_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Scan not found")

    if state.scan_status not in (ScanStatus.COMPLETE, ScanStatus.FAILED):
        return {
            "session_id": state.session_id,
            "status": state.scan_status.value,
            "progress_pct": state.progress_pct,
            "message": "Scan still in progress. Use /progress endpoint to track.",
        }

    return _state_to_response(state)


@app.get("/api/scan/{session_id}/report")
async def get_report(session_id: str):
    """Get the HTML report for a completed scan."""
    state = get_scan_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Scan not found")

    if state.scan_status != ScanStatus.COMPLETE:
        raise HTTPException(status_code=400, detail="Scan not complete yet")

    return HTMLResponse(content=state.closer_data.report_html)


@app.get("/api/scan/{session_id}/fixes")
async def get_fixes(session_id: str):
    """Get the remediation fixes for a completed scan."""
    state = get_scan_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Scan not found")

    return {
        "session_id": state.session_id,
        "total_fixes": state.engineer_data.total_fixes,
        "auto_fixable": state.engineer_data.auto_fixable,
        "manual_review_needed": state.engineer_data.manual_review_needed,
        "fixes": [fix.model_dump() for fix in state.engineer_data.fixes],
        "widget_script": state.engineer_data.widget_injection_script,
    }


@app.get("/api/scans")
async def list_scans():
    """List all scans (for dashboard)."""
    scans = get_all_scans()
    return [
        {
            "session_id": s.session_id,
            "url": s.target_url,
            "status": s.scan_status.value,
            "grade": s.auditor_data.grade.value if s.scan_status == ScanStatus.COMPLETE else None,
            "violations": s.auditor_data.total_violations if s.scan_status == ScanStatus.COMPLETE else None,
            "progress": s.progress_pct,
        }
        for s in scans
    ]


@app.get("/api/health")
async def health():
    return {"status": "healthy", "version": "2.0.0"}


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _state_to_response(state: ScanState) -> dict:
    """Convert a ScanState to an API response dict."""
    return {
        "session_id": state.session_id,
        "target_url": state.target_url,
        "status": state.scan_status.value,
        "error": state.error,
        "grade": state.auditor_data.grade.value,
        "score": state.auditor_data.weighted_score,
        "lawsuit_risk_score": state.auditor_data.lawsuit_risk_score,
        "total_violations": state.auditor_data.total_violations,
        "critical_count": state.auditor_data.critical_count,
        "serious_count": state.auditor_data.serious_count,
        "moderate_count": state.auditor_data.moderate_count,
        "minor_count": state.auditor_data.minor_count,
        "perceivable_issues": state.auditor_data.perceivable_issues,
        "operable_issues": state.auditor_data.operable_issues,
        "understandable_issues": state.auditor_data.understandable_issues,
        "robust_issues": state.auditor_data.robust_issues,
        "violations": [v.model_dump() for v in state.auditor_data.violations],
        "fixes": [f.model_dump() for f in state.engineer_data.fixes],
        "checks_passed": state.auditor_data.checks_passed,
        "checks_failed": state.auditor_data.checks_failed,
        "headline": state.closer_data.generated_headline,
        "subheadline": state.closer_data.generated_subheadline,
        "plain_english_summary": state.closer_data.plain_english_summary,
        "scare_points": state.closer_data.scare_points,
        "report_html": state.closer_data.report_html,
        "pdf_url": state.closer_data.pdf_url,
        "images_found": state.scout_data.images_found,
        "forms_found": state.scout_data.forms_found,
        "links_found": state.scout_data.links_found,
        "page_title": state.scout_data.page_title,
        "load_time_ms": state.scout_data.load_time_ms,
    }


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.server:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        reload=True,
    )
