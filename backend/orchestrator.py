"""
The Orchestrator - Pipeline Controller
========================================
Manages the Agent A -> B -> C -> D sequential pipeline.
Maintains state object and handles handoffs between agents.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from backend.agent_auditor import run_auditor
from backend.agent_closer import run_closer
from backend.agent_engineer import run_engineer
from backend.agent_scout import run_scout
from backend.models import ScanState, ScanStatus

logger = logging.getLogger("complianceguard.orchestrator")


# In-memory store for active scans
_active_scans: dict[str, ScanState] = {}


def get_scan_state(session_id: str) -> ScanState | None:
    """Retrieve a scan state by session ID."""
    return _active_scans.get(session_id)


def get_all_scans() -> list[ScanState]:
    """Get all scan states."""
    return list(_active_scans.values())


async def run_audit(url: str, tier: str = "free") -> ScanState:
    """
    Main orchestration function.
    Calls Agent A -> B -> C -> D in sequence, passing the shared state.
    
    Args:
        url: The target URL to scan
        tier: "free" (homepage only) or "paid" (multi-page)
    
    Returns:
        The completed ScanState with all agent data populated.
    """
    # Normalize URL
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    # Initialize state
    state = ScanState(target_url=url, scan_tier=tier)
    _active_scans[state.session_id] = state

    logger.info(f"═══════════════════════════════════════════════════")
    logger.info(f"  Orchestrator: Starting audit pipeline")
    logger.info(f"  Session: {state.session_id}")
    logger.info(f"  Target:  {url}")
    logger.info(f"  Tier:    {tier}")
    logger.info(f"═══════════════════════════════════════════════════")

    try:
        # ── Step 1: Agent A — The Scout ──────────────────────────
        logger.info("[ STEP 1/4 ] Handing off to Agent A: The Scout")
        state = await run_scout(state)
        if state.scan_status == ScanStatus.FAILED:
            logger.error(f"Pipeline aborted at Scout: {state.error}")
            return state

        # ── Step 2: Agent B — The Auditor ────────────────────────
        logger.info("[ STEP 2/4 ] Handing off to Agent B: The Auditor")
        state = await run_auditor(state)
        if state.scan_status == ScanStatus.FAILED:
            logger.error(f"Pipeline aborted at Auditor: {state.error}")
            return state

        # ── Step 3: Agent C — The Engineer ───────────────────────
        logger.info("[ STEP 3/4 ] Handing off to Agent C: The Engineer")
        state = await run_engineer(state)
        if state.scan_status == ScanStatus.FAILED:
            logger.error(f"Pipeline aborted at Engineer: {state.error}")
            return state

        # ── Step 4: Agent D — The Closer ─────────────────────────
        logger.info("[ STEP 4/4 ] Handing off to Agent D: The Closer")
        state = await run_closer(state)
        if state.scan_status == ScanStatus.FAILED:
            logger.error(f"Pipeline aborted at Closer: {state.error}")
            return state

        logger.info(f"═══════════════════════════════════════════════════")
        logger.info(f"  ✅ Pipeline complete!")
        logger.info(f"  Grade: {state.auditor_data.grade.value}")
        logger.info(f"  Violations: {state.auditor_data.total_violations}")
        logger.info(f"  Lawsuit Risk: {state.auditor_data.lawsuit_risk_score}%")
        logger.info(f"═══════════════════════════════════════════════════")

    except Exception as e:
        logger.error(f"Orchestrator error: {e}", exc_info=True)
        state.error = f"Pipeline error: {str(e)}"
        state.scan_status = ScanStatus.FAILED

    # Update stored state
    _active_scans[state.session_id] = state
    return state
