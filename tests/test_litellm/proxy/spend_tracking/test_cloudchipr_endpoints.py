import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath("../../../.."))

import litellm.proxy.proxy_server as ps
from litellm.proxy._types import LitellmUserRoles, UserAPIKeyAuth
from litellm.proxy.proxy_server import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.asyncio
async def test_delete_cloudchipr_settings_success(client, monkeypatch):
    mock_config = MagicMock()
    mock_config.param_name = "cloudchipr_settings"
    mock_config.param_value = {
        "api_key": "encrypted_key",
        "connection_id": "conn_123",
        "timezone": "UTC",
    }

    mock_litellm_config = MagicMock()
    mock_litellm_config.find_first = AsyncMock(return_value=mock_config)
    mock_litellm_config.delete = AsyncMock(return_value=mock_config)

    mock_prisma = MagicMock()
    mock_prisma.db = MagicMock()
    mock_prisma.db.litellm_config = mock_litellm_config

    monkeypatch.setattr(ps, "prisma_client", mock_prisma)

    app.dependency_overrides[ps.user_api_key_auth] = lambda: UserAPIKeyAuth(
        user_role=LitellmUserRoles.PROXY_ADMIN, user_id="admin_user"
    )

    try:
        response = client.delete("/cloudchipr/delete")
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Cloudchipr settings deleted successfully"
        assert data["status"] == "success"
        mock_litellm_config.find_first.assert_awaited_once()
        mock_litellm_config.delete.assert_awaited_once()
    finally:
        app.dependency_overrides.pop(ps.user_api_key_auth, None)


@pytest.mark.asyncio
async def test_delete_cloudchipr_settings_not_found(client, monkeypatch):
    mock_litellm_config = MagicMock()
    mock_litellm_config.find_first = AsyncMock(return_value=None)

    mock_prisma = MagicMock()
    mock_prisma.db = MagicMock()
    mock_prisma.db.litellm_config = mock_litellm_config

    monkeypatch.setattr(ps, "prisma_client", mock_prisma)

    app.dependency_overrides[ps.user_api_key_auth] = lambda: UserAPIKeyAuth(
        user_role=LitellmUserRoles.PROXY_ADMIN, user_id="admin_user"
    )

    try:
        response = client.delete("/cloudchipr/delete")
        assert response.status_code == 404
        data = response.json()
        assert "error" in data["detail"]
        assert "Cloudchipr settings not found" in data["detail"]["error"]
        mock_litellm_config.find_first.assert_awaited_once()
        mock_litellm_config.delete.assert_not_called()
    finally:
        app.dependency_overrides.pop(ps.user_api_key_auth, None)


@pytest.mark.asyncio
async def test_get_cloudchipr_settings_success(client, monkeypatch):
    """Test GET /cloudchipr/settings returns settings when configured"""
    mock_config = MagicMock()
    mock_config.param_name = "cloudchipr_settings"
    mock_config.param_value = {
        "api_key": "encrypted_key",
        "connection_id": "conn_123",
        "timezone": "UTC",
    }

    mock_litellm_config = MagicMock()
    mock_litellm_config.find_first = AsyncMock(return_value=mock_config)

    mock_prisma = MagicMock()
    mock_prisma.db = MagicMock()
    mock_prisma.db.litellm_config = mock_litellm_config

    monkeypatch.setattr(ps, "prisma_client", mock_prisma)

    with patch(
        "litellm.proxy.spend_tracking.cloudchipr_endpoints.decrypt_value_helper"
    ) as mock_decrypt:
        mock_decrypt.return_value = "decrypted_api_key"

        with patch(
            "litellm.proxy.spend_tracking.cloudchipr_endpoints._sensitive_masker"
        ) as mock_masker:
            mock_masker.mask_dict.return_value = {"api_key": "test****key"}

            app.dependency_overrides[ps.user_api_key_auth] = lambda: UserAPIKeyAuth(
                user_role=LitellmUserRoles.PROXY_ADMIN, user_id="admin_user"
            )

            try:
                response = client.get("/cloudchipr/settings")
                assert response.status_code == 200
                data = response.json()
                assert data["connection_id"] == "conn_123"
                assert data["timezone"] == "UTC"
                assert data["status"] == "configured"
                assert data["api_key_masked"] == "test****key"
                mock_litellm_config.find_first.assert_awaited_once()
            finally:
                app.dependency_overrides.pop(ps.user_api_key_auth, None)


@pytest.mark.asyncio
async def test_get_cloudchipr_settings_not_configured(client, monkeypatch):
    """Test GET /cloudchipr/settings returns 200 with null values when not configured"""
    mock_litellm_config = MagicMock()
    mock_litellm_config.find_first = AsyncMock(return_value=None)

    mock_prisma = MagicMock()
    mock_prisma.db = MagicMock()
    mock_prisma.db.litellm_config = mock_litellm_config

    monkeypatch.setattr(ps, "prisma_client", mock_prisma)

    app.dependency_overrides[ps.user_api_key_auth] = lambda: UserAPIKeyAuth(
        user_role=LitellmUserRoles.PROXY_ADMIN, user_id="admin_user"
    )

    try:
        response = client.get("/cloudchipr/settings")
        assert response.status_code == 200
        data = response.json()
        assert data["api_key_masked"] is None
        assert data["connection_id"] is None
        assert data["timezone"] is None
        assert data["status"] is None
        mock_litellm_config.find_first.assert_awaited_once()
    finally:
        app.dependency_overrides.pop(ps.user_api_key_auth, None)


@pytest.mark.asyncio
async def test_start_cloudchipr_backfill_with_explicit_range(client, monkeypatch):
    """POST /cloudchipr/backfill with an explicit range calls the runner."""
    from litellm.integrations.cloudchipr import backfill as cb

    app.dependency_overrides[ps.user_api_key_auth] = lambda: UserAPIKeyAuth(
        user_role=LitellmUserRoles.PROXY_ADMIN, user_id="admin_user"
    )

    with (
        patch(
            "litellm.proxy.spend_tracking.cloudchipr_endpoints.is_cloudchipr_setup",
            AsyncMock(return_value=True),
        ),
        patch.object(
            cb,
            "start_backfill",
            return_value={"job_id": "job_abc", "already_running": False},
        ) as start_mock,
    ):
        try:
            response = client.post(
                "/cloudchipr/backfill",
                json={"start_date": "2026-04-01", "end_date": "2026-04-03"},
            )
        finally:
            app.dependency_overrides.pop(ps.user_api_key_auth, None)

    assert response.status_code == 202
    data = response.json()
    assert data["job_id"] == "job_abc"
    assert data["already_running"] is False
    start_mock.assert_called_once()
    args = start_mock.call_args.args
    assert args[0].isoformat() == "2026-04-01"
    assert args[1].isoformat() == "2026-04-03"


@pytest.mark.asyncio
async def test_start_cloudchipr_backfill_rejects_when_not_configured(client, monkeypatch):
    """If Cloudchipr is not configured, the endpoint returns 400."""
    app.dependency_overrides[ps.user_api_key_auth] = lambda: UserAPIKeyAuth(
        user_role=LitellmUserRoles.PROXY_ADMIN, user_id="admin_user"
    )

    with patch(
        "litellm.proxy.spend_tracking.cloudchipr_endpoints.is_cloudchipr_setup",
        AsyncMock(return_value=False),
    ):
        try:
            response = client.post(
                "/cloudchipr/backfill",
                json={"start_date": "2026-04-01", "end_date": "2026-04-03"},
            )
        finally:
            app.dependency_overrides.pop(ps.user_api_key_auth, None)

    assert response.status_code == 400
    assert "Cloudchipr is not configured" in response.json()["detail"]["error"]


@pytest.mark.asyncio
async def test_start_cloudchipr_backfill_rejects_reversed_range(client, monkeypatch):
    """start_date > end_date is a 400."""
    app.dependency_overrides[ps.user_api_key_auth] = lambda: UserAPIKeyAuth(
        user_role=LitellmUserRoles.PROXY_ADMIN, user_id="admin_user"
    )

    with patch(
        "litellm.proxy.spend_tracking.cloudchipr_endpoints.is_cloudchipr_setup",
        AsyncMock(return_value=True),
    ):
        try:
            response = client.post(
                "/cloudchipr/backfill",
                json={"start_date": "2026-04-05", "end_date": "2026-04-01"},
            )
        finally:
            app.dependency_overrides.pop(ps.user_api_key_auth, None)

    assert response.status_code == 400
    assert "must be on or before" in response.json()["detail"]["error"]


@pytest.mark.asyncio
async def test_backfill_status_merges_runtime_and_persisted(client, monkeypatch):
    """GET /cloudchipr/backfill/status returns runtime state plus persisted last-run fields."""
    from litellm.integrations.cloudchipr import backfill as cb

    app.dependency_overrides[ps.user_api_key_auth] = lambda: UserAPIKeyAuth(
        user_role=LitellmUserRoles.PROXY_ADMIN, user_id="admin_user"
    )

    runtime = {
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

    with (
        patch.object(cb, "get_status", return_value=runtime),
        patch(
            "litellm.proxy.spend_tracking.cloudchipr_endpoints._get_cloudchipr_state",
            AsyncMock(
                return_value={
                    "last_backfill_completed_at": "2026-04-18T10:00:00+00:00",
                    "last_backfill_through_date": "2026-04-17",
                }
            ),
        ),
    ):
        try:
            response = client.get("/cloudchipr/backfill/status")
        finally:
            app.dependency_overrides.pop(ps.user_api_key_auth, None)

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "idle"
    assert data["last_backfill_through_date"] == "2026-04-17"
    assert data["last_backfill_completed_at"] == "2026-04-18T10:00:00+00:00"


@pytest.mark.asyncio
async def test_get_cloudchipr_settings_empty_param_value(client, monkeypatch):
    """Test GET /cloudchipr/settings returns 200 with null values when param_value is None"""
    mock_config = MagicMock()
    mock_config.param_name = "cloudchipr_settings"
    mock_config.param_value = None

    mock_litellm_config = MagicMock()
    mock_litellm_config.find_first = AsyncMock(return_value=mock_config)

    mock_prisma = MagicMock()
    mock_prisma.db = MagicMock()
    mock_prisma.db.litellm_config = mock_litellm_config

    monkeypatch.setattr(ps, "prisma_client", mock_prisma)

    app.dependency_overrides[ps.user_api_key_auth] = lambda: UserAPIKeyAuth(
        user_role=LitellmUserRoles.PROXY_ADMIN, user_id="admin_user"
    )

    try:
        response = client.get("/cloudchipr/settings")
        assert response.status_code == 200
        data = response.json()
        assert data["api_key_masked"] is None
        assert data["connection_id"] is None
        assert data["timezone"] is None
        assert data["status"] is None
        mock_litellm_config.find_first.assert_awaited_once()
    finally:
        app.dependency_overrides.pop(ps.user_api_key_auth, None)
