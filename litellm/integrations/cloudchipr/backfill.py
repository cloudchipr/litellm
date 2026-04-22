"""
Cloudchipr historical backfill runner.

Iterates a user-specified UTC date range one day at a time, calling
``CloudchiprLogger.export_usage_data`` with a 24-hour window per day. Each
day's payload uses ``operation="replace_hourly"`` so re-running the backfill
is idempotent on Cloudchipr's side.

Concurrency is serialized in-process via a module-level ``_running`` flag;
only one backfill can run at a time per pod. In multi-pod deployments the
flag is not shared, so two pods could run in parallel — still safe thanks to
``replace_hourly`` but wasteful. If that becomes a problem, promote the flag
to a Redis lock using the existing ``pod_lock_manager``.

Runtime state (progress, errors) lives in ``_state`` and is lost on restart.
On successful completion we persist ``last_backfill_completed_at`` and
``last_backfill_through_date`` to the ``cloudchipr_state`` row in
``LiteLLM_Config`` so the UI can show "last backfilled at" and default the
next run's start date.
"""

import asyncio
import uuid
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional

from litellm._logging import verbose_logger

_running: bool = False
_state: Dict[str, Any] = {
    "status": "idle",
    "job_id": None,
    "start_date": None,
    "end_date": None,
    "current_date": None,
    "total_days": 0,
    "days_done": 0,
    "started_at": None,
    "completed_at": None,
    "errors": [],
}


def get_status() -> Dict[str, Any]:
    """Return a deep copy of the current in-memory backfill state."""
    return deepcopy(_state)


def is_running() -> bool:
    return _running


def start_backfill(
    start_date: date, end_date: date
) -> Dict[str, Any]:
    """
    Kick off a backfill in the background. If one is already running, return
    the existing job id with ``already_running=True`` and do not start a new
    task.
    """
    global _running, _state

    if _running:
        return {
            "job_id": _state.get("job_id") or "",
            "already_running": True,
        }

    job_id = uuid.uuid4().hex
    total_days = (end_date - start_date).days + 1

    _running = True
    _state = {
        "status": "running",
        "job_id": job_id,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "current_date": None,
        "total_days": total_days,
        "days_done": 0,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": None,
        "errors": [],
    }

    asyncio.create_task(_run(start_date, end_date))
    return {"job_id": job_id, "already_running": False}


async def _run(start_date: date, end_date: date) -> None:
    """Iterate the date range one UTC day at a time and export each."""
    global _running, _state

    try:
        logger = await _resolve_logger()
        if logger is None:
            _state["status"] = "failed"
            _state["errors"].append(
                {
                    "date": start_date.isoformat(),
                    "error": "Cloudchipr is not configured; cannot run backfill.",
                }
            )
            _state["completed_at"] = datetime.now(timezone.utc).isoformat()
            verbose_logger.warning(
                "Cloudchipr backfill aborted: no CloudchiprLogger available."
            )
            return

        verbose_logger.info(
            "Cloudchipr backfill: starting job_id=%s range=%s → %s (%d days)",
            _state["job_id"],
            start_date.isoformat(),
            end_date.isoformat(),
            _state["total_days"],
        )

        current = start_date
        while current <= end_date:
            day_str = current.isoformat()
            _state["current_date"] = day_str

            try:
                await logger.export_usage_data(
                    operation="replace_hourly",
                    usage_date=day_str,
                )
                verbose_logger.info(
                    "Cloudchipr backfill: exported %s (%d/%d)",
                    day_str,
                    _state["days_done"] + 1,
                    _state["total_days"],
                )
            except Exception as exc:
                err_msg = str(exc)
                verbose_logger.error(
                    "Cloudchipr backfill: error exporting %s: %s",
                    current.isoformat(),
                    err_msg,
                )
                _state["errors"].append(
                    {"date": current.isoformat(), "error": err_msg}
                )

            _state["days_done"] += 1
            current = current + timedelta(days=1)
            # Yield back to the loop between days so other tasks make progress.
            await asyncio.sleep(0)

        if _state["errors"]:
            _state["status"] = "completed_with_errors"
        else:
            _state["status"] = "completed"
        _state["completed_at"] = datetime.now(timezone.utc).isoformat()

        await _persist_completion(end_date)

        verbose_logger.info(
            "Cloudchipr backfill: finished job_id=%s status=%s errors=%d",
            _state["job_id"],
            _state["status"],
            len(_state["errors"]),
        )
    except Exception as exc:
        _state["status"] = "failed"
        _state["completed_at"] = datetime.now(timezone.utc).isoformat()
        _state["errors"].append(
            {"date": _state.get("current_date") or "", "error": str(exc)}
        )
        verbose_logger.exception("Cloudchipr backfill: fatal error")
    finally:
        _running = False


async def _resolve_logger() -> Optional[Any]:
    """
    Return the CloudchiprLogger to use for the backfill.

    Prefer the instance already registered in ``litellm.callbacks`` (wired up
    at startup or when settings were saved). Fall back to instantiating one
    from the DB settings — useful if the backfill endpoint is hit before
    settings have been written to callbacks.
    """
    import litellm
    from litellm.integrations.cloudchipr.cloudchipr import CloudchiprLogger
    from litellm.proxy.spend_tracking.cloudchipr_endpoints import (
        _get_cloudchipr_settings,
    )

    loggers = litellm.logging_callback_manager.get_custom_loggers_for_type(
        callback_type=CloudchiprLogger
    )
    if loggers:
        return loggers[0]

    settings = await _get_cloudchipr_settings()
    if not settings:
        return None

    return CloudchiprLogger(
        api_key=settings.get("api_key"),
        connection_id=settings.get("connection_id"),
        timezone=settings.get("timezone"),
    )


async def _persist_completion(end_date: date) -> None:
    """Persist end-of-run state so the UI can show 'last backfilled at'."""
    from litellm.proxy.spend_tracking.cloudchipr_endpoints import (
        _get_cloudchipr_state,
        _set_cloudchipr_state,
    )

    try:
        current = await _get_cloudchipr_state()
        current["last_backfill_completed_at"] = _state["completed_at"]
        current["last_backfill_through_date"] = end_date.isoformat()
        await _set_cloudchipr_state(current)
    except Exception as exc:
        verbose_logger.warning(
            "Cloudchipr backfill: failed to persist completion state: %s", exc
        )
