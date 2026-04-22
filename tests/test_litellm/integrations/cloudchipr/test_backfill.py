"""Tests for litellm.integrations.cloudchipr.backfill."""

from datetime import date
from unittest.mock import AsyncMock, patch

import pytest

from litellm.integrations.cloudchipr import backfill as cb


def _reset_state():
    """Reset the module-level singletons between tests."""
    cb._running = False
    cb._state = {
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


@pytest.fixture(autouse=True)
def reset_backfill_state():
    _reset_state()
    yield
    _reset_state()


@pytest.mark.asyncio
async def test_run_exports_each_day_with_usage_date():
    """_run should call export_usage_data once per UTC day, filtering on usage_date."""
    start, end = date(2026, 4, 10), date(2026, 4, 12)
    cb._running = True
    cb._state.update(
        {
            "status": "running",
            "job_id": "job_1",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "total_days": 3,
            "days_done": 0,
        }
    )

    fake_logger = AsyncMock()
    fake_logger.export_usage_data = AsyncMock()

    with (
        patch.object(cb, "_resolve_logger", AsyncMock(return_value=fake_logger)),
        patch.object(cb, "_persist_completion", AsyncMock()) as persist_mock,
    ):
        await cb._run(start, end)

    usage_dates = [
        call.kwargs["usage_date"]
        for call in fake_logger.export_usage_data.await_args_list
    ]
    assert usage_dates == ["2026-04-10", "2026-04-11", "2026-04-12"]
    assert cb._state["status"] == "completed"
    assert cb._state["days_done"] == 3
    assert cb._state["errors"] == []
    persist_mock.assert_awaited_once_with(end)


@pytest.mark.asyncio
async def test_run_captures_per_day_errors_and_continues():
    """Exceptions on one day are recorded and the loop continues."""
    start, end = date(2026, 4, 10), date(2026, 4, 12)
    cb._running = True
    cb._state.update(
        {
            "status": "running",
            "job_id": "job_2",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "total_days": 3,
            "days_done": 0,
        }
    )

    fake_logger = AsyncMock()

    async def flaky_export(operation, usage_date):
        if usage_date == "2026-04-11":
            raise RuntimeError("boom")

    fake_logger.export_usage_data = AsyncMock(side_effect=flaky_export)

    with (
        patch.object(cb, "_resolve_logger", AsyncMock(return_value=fake_logger)),
        patch.object(cb, "_persist_completion", AsyncMock()),
    ):
        await cb._run(start, end)

    assert fake_logger.export_usage_data.await_count == 3
    assert cb._state["status"] == "completed_with_errors"
    assert cb._state["days_done"] == 3
    assert len(cb._state["errors"]) == 1
    assert cb._state["errors"][0]["date"] == "2026-04-11"
    assert "boom" in cb._state["errors"][0]["error"]


@pytest.mark.asyncio
async def test_run_without_resolved_logger_marks_failed():
    """When no logger is configured, mark the run failed and skip exports."""
    start, end = date(2026, 4, 10), date(2026, 4, 10)
    cb._running = True
    cb._state.update(
        {
            "status": "running",
            "job_id": "job_3",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "total_days": 1,
        }
    )

    with (
        patch.object(cb, "_resolve_logger", AsyncMock(return_value=None)),
        patch.object(cb, "_persist_completion", AsyncMock()) as persist_mock,
    ):
        await cb._run(start, end)

    assert cb._state["status"] == "failed"
    assert cb._state["errors"]
    persist_mock.assert_not_awaited()


def test_start_backfill_rejects_concurrent_runs():
    """A second start_backfill call while running returns already_running."""
    cb._running = True
    cb._state["job_id"] = "existing_job"

    result = cb.start_backfill(date(2026, 4, 10), date(2026, 4, 11))

    assert result == {"job_id": "existing_job", "already_running": True}


def test_start_backfill_initializes_state_and_spawns_task(monkeypatch):
    """A fresh call flips _running and spawns the async runner."""
    spawned = {}

    def fake_create_task(coro):
        spawned["coro"] = coro
        # Close the coroutine so we don't warn about un-awaited coroutines.
        coro.close()
        return None

    monkeypatch.setattr(cb.asyncio, "create_task", fake_create_task)

    result = cb.start_backfill(date(2026, 4, 10), date(2026, 4, 12))

    assert result["already_running"] is False
    assert result["job_id"]
    assert cb._running is True
    assert cb._state["status"] == "running"
    assert cb._state["total_days"] == 3
    assert cb._state["start_date"] == "2026-04-10"
    assert cb._state["end_date"] == "2026-04-12"
    assert "coro" in spawned
