import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException

from litellm._logging import verbose_proxy_logger
from litellm.litellm_core_utils.sensitive_data_masker import SensitiveDataMasker
from litellm.proxy._types import CommonProxyErrors, LitellmUserRoles, UserAPIKeyAuth
from litellm.proxy.auth.user_api_key_auth import user_api_key_auth
from litellm.proxy.common_utils.encrypt_decrypt_utils import (
    decrypt_value_helper,
    encrypt_value_helper,
)
from litellm.types.proxy.cloudchipr_endpoints import (
    CloudchiprBackfillRequest,
    CloudchiprBackfillStartResponse,
    CloudchiprBackfillStatus,
    CloudchiprExportRequest,
    CloudchiprExportResponse,
    CloudchiprInitRequest,
    CloudchiprInitResponse,
    CloudchiprSettingsUpdate,
    CloudchiprSettingsView,
)

router = APIRouter()

_sensitive_masker = SensitiveDataMasker()


async def _set_cloudchipr_settings(api_key: str, connection_id: str, timezone: str):
    """
    Store Cloudchipr settings in the database with encrypted API key.

    Args:
        api_key: Cloudchipr API key to encrypt and store
        connection_id: Cloudchipr connection ID
        timezone: Timezone for date handling
    """
    from litellm.proxy.proxy_server import prisma_client

    if prisma_client is None:
        raise HTTPException(
            status_code=500,
            detail={"error": CommonProxyErrors.db_not_connected_error.value},
        )

    encrypted_api_key = encrypt_value_helper(api_key)

    cloudchipr_settings = {
        "api_key": encrypted_api_key,
        "connection_id": connection_id,
        "timezone": timezone,
    }

    await prisma_client.db.litellm_config.upsert(
        where={"param_name": "cloudchipr_settings"},
        data={
            "create": {
                "param_name": "cloudchipr_settings",
                "param_value": json.dumps(cloudchipr_settings),
            },
            "update": {"param_value": json.dumps(cloudchipr_settings)},
        },
    )


async def _get_cloudchipr_settings():
    """
    Retrieve Cloudchipr settings from the database with decrypted API key.

    Returns:
        dict: Cloudchipr settings with decrypted API key, or empty dict if not configured
    """
    from litellm.proxy.proxy_server import prisma_client

    if prisma_client is None:
        raise HTTPException(
            status_code=500,
            detail={"error": CommonProxyErrors.db_not_connected_error.value},
        )

    cloudchipr_config = await prisma_client.db.litellm_config.find_first(
        where={"param_name": "cloudchipr_settings"}
    )
    if cloudchipr_config is None or cloudchipr_config.param_value is None:
        return {}

    if isinstance(cloudchipr_config.param_value, dict):
        settings = cloudchipr_config.param_value
    elif isinstance(cloudchipr_config.param_value, str):
        settings = json.loads(cloudchipr_config.param_value)
    else:
        settings = dict(cloudchipr_config.param_value)

    encrypted_api_key = settings.get("api_key")
    if encrypted_api_key:
        decrypted_api_key = decrypt_value_helper(
            encrypted_api_key, key="cloudchipr_api_key", exception_type="error"
        )
        if decrypted_api_key is None:
            raise HTTPException(
                status_code=500,
                detail={
                    "error": "Failed to decrypt Cloudchipr API key. Check your salt key configuration."
                },
            )
        settings["api_key"] = decrypted_api_key

    return settings


async def _get_cloudchipr_state() -> Dict[str, Any]:
    """
    Retrieve the cloudchipr_state row (runtime state persisted across restarts:
    last backfill completion, etc.). Returns an empty dict if not present.
    """
    from litellm.proxy.proxy_server import prisma_client

    if prisma_client is None:
        raise HTTPException(
            status_code=500,
            detail={"error": CommonProxyErrors.db_not_connected_error.value},
        )

    row = await prisma_client.db.litellm_config.find_first(
        where={"param_name": "cloudchipr_state"}
    )
    if row is None or row.param_value is None:
        return {}

    if isinstance(row.param_value, dict):
        return dict(row.param_value)
    if isinstance(row.param_value, str):
        try:
            return json.loads(row.param_value)
        except json.JSONDecodeError:
            return {}
    return dict(row.param_value)


async def _set_cloudchipr_state(state: Dict[str, Any]) -> None:
    """Upsert the cloudchipr_state row with the given dict."""
    from litellm.proxy.proxy_server import prisma_client

    if prisma_client is None:
        raise HTTPException(
            status_code=500,
            detail={"error": CommonProxyErrors.db_not_connected_error.value},
        )

    await prisma_client.db.litellm_config.upsert(
        where={"param_name": "cloudchipr_state"},
        data={
            "create": {
                "param_name": "cloudchipr_state",
                "param_value": json.dumps(state),
            },
            "update": {"param_value": json.dumps(state)},
        },
    )


async def _get_earliest_daily_spend_date() -> Optional[date]:
    """
    Return the earliest ``date`` value in ``LiteLLM_DailyUserSpend`` as a
    ``datetime.date``, or ``None`` if the table is empty.
    """
    from litellm.proxy.proxy_server import prisma_client

    if prisma_client is None:
        return None

    row = await prisma_client.db.litellm_dailyuserspend.find_first(
        order={"date": "asc"},
    )
    if row is None or not row.date:
        return None

    try:
        return datetime.strptime(row.date, "%Y-%m-%d").date()
    except ValueError:
        return None


@router.get(
    "/cloudchipr/settings",
    tags=["Cloudchipr"],
    dependencies=[Depends(user_api_key_auth)],
    response_model=CloudchiprSettingsView,
)
async def get_cloudchipr_settings(
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),
):
    """
    View current Cloudchipr settings.

    Returns the current Cloudchipr configuration with the API key masked for security.
    Only the first 4 and last 4 characters of the API key are shown.
    Returns null/empty values when settings are not configured.

    Only admin users can view Cloudchipr settings.
    """
    if user_api_key_dict.user_role != LitellmUserRoles.PROXY_ADMIN:
        raise HTTPException(
            status_code=403,
            detail={"error": CommonProxyErrors.not_allowed_access.value},
        )

    try:
        settings = await _get_cloudchipr_settings()

        if not settings:
            return CloudchiprSettingsView(
                api_key_masked=None,
                connection_id=None,
                timezone=None,
                status=None,
            )

        masked_settings = _sensitive_masker.mask_dict(settings)

        return CloudchiprSettingsView(
            api_key_masked=masked_settings.get("api_key"),
            connection_id=settings.get("connection_id"),
            timezone=settings.get("timezone"),
            status="configured",
        )

    except HTTPException as e:
        raise e
    except Exception as e:
        verbose_proxy_logger.error("Error retrieving Cloudchipr settings: %s", str(e))
        raise HTTPException(
            status_code=500,
            detail={"error": f"Failed to retrieve Cloudchipr settings: {str(e)}"},
        )


@router.put(
    "/cloudchipr/settings",
    tags=["Cloudchipr"],
    dependencies=[Depends(user_api_key_auth)],
    response_model=CloudchiprInitResponse,
)
async def update_cloudchipr_settings(
    request: CloudchiprSettingsUpdate,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),
):
    """
    Update existing Cloudchipr settings.

    Allows updating individual Cloudchipr configuration fields without requiring all fields.
    Only provided fields will be updated; others will remain unchanged.

    Parameters:
    - api_key: (Optional) New Cloudchipr API key for authentication
    - connection_id: (Optional) New Cloudchipr connection ID for data submission
    - timezone: (Optional) New timezone for date handling

    Only admin users can update Cloudchipr settings.
    """
    if user_api_key_dict.user_role != LitellmUserRoles.PROXY_ADMIN:
        raise HTTPException(
            status_code=403,
            detail={"error": CommonProxyErrors.not_allowed_access.value},
        )

    if not any([request.api_key, request.connection_id, request.timezone]):
        raise HTTPException(
            status_code=400,
            detail={"error": "At least one field must be provided for update"},
        )

    try:
        current_settings = await _get_cloudchipr_settings()

        updated_api_key = (
            request.api_key
            if request.api_key is not None
            else current_settings["api_key"]
        )
        updated_connection_id = (
            request.connection_id
            if request.connection_id is not None
            else current_settings["connection_id"]
        )
        updated_timezone = (
            request.timezone
            if request.timezone is not None
            else current_settings["timezone"]
        )

        await _set_cloudchipr_settings(
            api_key=updated_api_key,
            connection_id=updated_connection_id,
            timezone=updated_timezone,
        )

        await _register_cloudchipr_logger_and_schedule()

        verbose_proxy_logger.info("Cloudchipr settings updated successfully")

        return CloudchiprInitResponse(
            message="Cloudchipr settings updated successfully", status="success"
        )

    except HTTPException as e:
        if e.status_code == 400:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "Cloudchipr settings not found. Please initialize settings first using /cloudchipr/init"
                },
            )
        raise e
    except Exception as e:
        verbose_proxy_logger.error("Error updating Cloudchipr settings: %s", str(e))
        raise HTTPException(
            status_code=500,
            detail={"error": f"Failed to update Cloudchipr settings: {str(e)}"},
        )


async def _register_cloudchipr_logger_and_schedule() -> None:
    """
    Instantiate a CloudchiprLogger from the current DB settings, register it as a
    callback (replacing any prior instance so credential updates take effect), and
    (re)schedule the background export job on the module-level proxy scheduler.

    Called after settings are written so scheduled exports start working without
    a proxy restart.
    """
    import litellm
    from litellm.integrations.cloudchipr.cloudchipr import CloudchiprLogger
    from litellm.proxy import proxy_server

    settings = await _get_cloudchipr_settings()
    if not settings:
        return

    litellm.logging_callback_manager.remove_callbacks_by_type(
        litellm.callbacks, CloudchiprLogger
    )
    cloudchipr_logger = CloudchiprLogger(
        api_key=settings.get("api_key"),
        connection_id=settings.get("connection_id"),
        timezone=settings.get("timezone"),
    )
    litellm.logging_callback_manager.add_litellm_callback(cloudchipr_logger)

    if proxy_server.scheduler is not None:
        await CloudchiprLogger.init_cloudchipr_background_job(
            scheduler=proxy_server.scheduler
        )


async def _unregister_cloudchipr_logger_and_unschedule() -> None:
    """
    Remove the CloudchiprLogger from callbacks and unschedule the background
    export job. Safe to call if the callback/job is not registered.

    Leaves the logger in place if Cloudchipr is still configured via
    config.yaml/env vars — that path re-registers the callback on next startup.
    """
    import litellm
    from apscheduler.jobstores.base import JobLookupError

    from litellm.constants import CLOUDCHIPR_EXPORT_USAGE_DATA_JOB_NAME
    from litellm.integrations.cloudchipr.cloudchipr import CloudchiprLogger
    from litellm.proxy import proxy_server

    if is_cloudchipr_setup_in_config():
        return

    litellm.logging_callback_manager.remove_callbacks_by_type(
        litellm.callbacks, CloudchiprLogger
    )

    if proxy_server.scheduler is not None:
        try:
            proxy_server.scheduler.remove_job(CLOUDCHIPR_EXPORT_USAGE_DATA_JOB_NAME)
        except JobLookupError:
            pass


async def is_cloudchipr_setup_in_db() -> bool:
    """
    Check if Cloudchipr is setup in the database.

    Returns:
        bool: True if Cloudchipr is active, False otherwise
    """
    try:
        from litellm.proxy.proxy_server import prisma_client

        if prisma_client is None:
            return False

        cloudchipr_config = await prisma_client.db.litellm_config.find_first(
            where={"param_name": "cloudchipr_settings"}
        )

        return (
            cloudchipr_config is not None and cloudchipr_config.param_value is not None
        )

    except Exception as e:
        verbose_proxy_logger.error("Error checking Cloudchipr status: %s", str(e))
        return False


def is_cloudchipr_setup_in_config() -> bool:
    """
    Check if Cloudchipr is setup in config.yaml or environment variables.

    Returns:
        bool: True if Cloudchipr is configured, False otherwise
    """
    import litellm

    return "cloudchipr" in litellm.callbacks


async def is_cloudchipr_setup() -> bool:
    """
    Check if Cloudchipr is setup in either config.yaml/env vars OR database.

    Returns:
        bool: True if Cloudchipr is configured anywhere, False otherwise
    """
    try:
        if is_cloudchipr_setup_in_config():
            return True

        if await is_cloudchipr_setup_in_db():
            return True

        return False

    except Exception as e:
        verbose_proxy_logger.error("Error checking Cloudchipr setup: %s", str(e))
        return False


@router.post(
    "/cloudchipr/init",
    tags=["Cloudchipr"],
    dependencies=[Depends(user_api_key_auth)],
    response_model=CloudchiprInitResponse,
)
async def init_cloudchipr_settings(
    request: CloudchiprInitRequest,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),
):
    """
    Initialize Cloudchipr settings and store in the database.

    This endpoint stores the Cloudchipr API key, connection ID, and timezone configuration
    in the proxy database for use by the Cloudchipr logger.

    Parameters:
    - api_key: Cloudchipr API key for authentication
    - connection_id: Cloudchipr connection ID for data submission
    - timezone: Timezone for date handling (default: UTC)

    Only admin users can configure Cloudchipr settings.
    """
    if user_api_key_dict.user_role != LitellmUserRoles.PROXY_ADMIN:
        raise HTTPException(
            status_code=403,
            detail={"error": CommonProxyErrors.not_allowed_access.value},
        )

    try:
        await _set_cloudchipr_settings(
            api_key=request.api_key,
            connection_id=request.connection_id,
            timezone=request.timezone,
        )

        await _register_cloudchipr_logger_and_schedule()

        verbose_proxy_logger.info("Cloudchipr settings initialized successfully")

        return CloudchiprInitResponse(
            message="Cloudchipr settings initialized successfully", status="success"
        )

    except Exception as e:
        verbose_proxy_logger.error("Error initializing Cloudchipr settings: %s", str(e))
        raise HTTPException(
            status_code=500,
            detail={"error": f"Failed to initialize Cloudchipr settings: {str(e)}"},
        )


@router.post(
    "/cloudchipr/dry-run",
    tags=["Cloudchipr"],
    dependencies=[Depends(user_api_key_auth)],
    response_model=CloudchiprExportResponse,
)
async def cloudchipr_dry_run_export(
    request: CloudchiprExportRequest,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),
):
    """
    Perform a dry run export using the Cloudchipr logger.

    This endpoint returns the data that would be exported without actually sending it to Cloudchipr.

    Parameters:
    - limit: Optional limit on number of records to process (default: 10000)

    Returns:
    - usage_data: Sample of the raw usage data (first 50 records)
    - transformed_data: Cloudchipr formatted data ready for export
    - summary: Statistics including total cost, tokens, and record counts

    Only admin users can perform Cloudchipr exports.
    """
    if user_api_key_dict.user_role != LitellmUserRoles.PROXY_ADMIN:
        raise HTTPException(
            status_code=403,
            detail={"error": CommonProxyErrors.not_allowed_access.value},
        )

    try:
        from litellm.integrations.cloudchipr.cloudchipr import CloudchiprLogger

        logger = CloudchiprLogger()
        dry_run_result = await logger.dry_run_export_usage_data(limit=request.limit)

        verbose_proxy_logger.info("Cloudchipr dry run export completed successfully")

        return CloudchiprExportResponse(
            message="Cloudchipr dry run export completed successfully.",
            status="success",
            dry_run_data=dry_run_result,
            summary=dry_run_result.get("summary") if dry_run_result else None,
        )

    except Exception as e:
        verbose_proxy_logger.error(
            "Error performing Cloudchipr dry run export: %s", str(e)
        )
        raise HTTPException(
            status_code=500,
            detail={"error": f"Failed to perform Cloudchipr dry run export: {str(e)}"},
        )


@router.post(
    "/cloudchipr/export",
    tags=["Cloudchipr"],
    dependencies=[Depends(user_api_key_auth)],
    response_model=CloudchiprExportResponse,
)
async def cloudchipr_export(
    request: CloudchiprExportRequest,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),
):
    """
    Perform an actual export using the Cloudchipr logger.

    This endpoint exports usage data to Cloudchipr API.

    Parameters:
    - limit: Optional limit on number of records to export
    - operation: Operation type ("replace_hourly" or "sum", default: "replace_hourly")

    Only admin users can perform Cloudchipr exports.
    """

    if user_api_key_dict.user_role != LitellmUserRoles.PROXY_ADMIN:
        raise HTTPException(
            status_code=403,
            detail={"error": CommonProxyErrors.not_allowed_access.value},
        )

    try:
        settings = await _get_cloudchipr_settings()

        from litellm.integrations.cloudchipr.cloudchipr import CloudchiprLogger

        logger = CloudchiprLogger(
            api_key=settings.get("api_key"),
            connection_id=settings.get("connection_id"),
            timezone=settings.get("timezone"),
        )
        await logger.export_usage_data(
            limit=request.limit,
            operation=request.operation,
            start_time_utc=request.start_time_utc,
            end_time_utc=request.end_time_utc,
        )

        verbose_proxy_logger.info("Cloudchipr export completed successfully")

        return CloudchiprExportResponse(
            message="Cloudchipr export completed successfully",
            status="success",
            dry_run_data=None,
            summary=None,
        )

    except Exception as e:
        verbose_proxy_logger.error("Error performing Cloudchipr export: %s", str(e))
        raise HTTPException(
            status_code=500,
            detail={"error": f"Failed to perform Cloudchipr export: {str(e)}"},
        )


@router.delete(
    "/cloudchipr/delete",
    tags=["Cloudchipr"],
    dependencies=[Depends(user_api_key_auth)],
    response_model=CloudchiprInitResponse,
)
async def delete_cloudchipr_settings(
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),
):
    """
    Delete Cloudchipr settings from the database.

    This endpoint removes the Cloudchipr configuration (API key, connection ID, timezone)
    from the proxy database. Only the Cloudchipr settings entry will be deleted;
    other configuration values in the database will remain unchanged.

    Only admin users can delete Cloudchipr settings.
    """
    if user_api_key_dict.user_role != LitellmUserRoles.PROXY_ADMIN:
        raise HTTPException(
            status_code=403,
            detail={"error": CommonProxyErrors.not_allowed_access.value},
        )

    try:
        from litellm.proxy.proxy_server import prisma_client

        if prisma_client is None:
            raise HTTPException(
                status_code=500,
                detail={"error": CommonProxyErrors.db_not_connected_error.value},
            )

        cloudchipr_config = await prisma_client.db.litellm_config.find_first(
            where={"param_name": "cloudchipr_settings"}
        )

        if cloudchipr_config is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "Cloudchipr settings not found"},
            )

        await prisma_client.db.litellm_config.delete(
            where={"param_name": "cloudchipr_settings"}
        )

        await _unregister_cloudchipr_logger_and_unschedule()

        verbose_proxy_logger.info("Cloudchipr settings deleted successfully")

        return CloudchiprInitResponse(
            message="Cloudchipr settings deleted successfully", status="success"
        )

    except HTTPException as e:
        raise e
    except Exception as e:
        verbose_proxy_logger.error("Error deleting Cloudchipr settings: %s", str(e))
        raise HTTPException(
            status_code=500,
            detail={"error": f"Failed to delete Cloudchipr settings: {str(e)}"},
        )


@router.post(
    "/cloudchipr/backfill",
    tags=["Cloudchipr"],
    dependencies=[Depends(user_api_key_auth)],
    response_model=CloudchiprBackfillStartResponse,
    status_code=202,
)
async def start_cloudchipr_backfill(
    request: CloudchiprBackfillRequest,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),
):
    """
    Kick off a one-day-at-a-time historical backfill.

    Resolves the date range as follows:
    - ``end_date`` defaults to today (UTC).
    - ``start_date`` defaults to ``last_backfill_through_date + 1`` (if a
      previous backfill completed), or to the earliest ``date`` in
      ``LiteLLM_DailyUserSpend``.

    Validates ``start_date <= end_date`` and that Cloudchipr is configured.

    Only one backfill runs at a time per pod; if one is already running, the
    existing ``job_id`` is returned with ``already_running=true``.

    Only admin users can start a backfill.
    """
    from litellm.integrations.cloudchipr import backfill as cloudchipr_backfill

    if user_api_key_dict.user_role != LitellmUserRoles.PROXY_ADMIN:
        raise HTTPException(
            status_code=403,
            detail={"error": CommonProxyErrors.not_allowed_access.value},
        )

    if not await is_cloudchipr_setup():
        raise HTTPException(
            status_code=400,
            detail={
                "error": (
                    "Cloudchipr is not configured. Save settings via "
                    "/cloudchipr/init before running a backfill."
                )
            },
        )

    end_date = request.end_date or datetime.now(timezone.utc).date()
    start_date = request.start_date
    if start_date is None:
        persisted = await _get_cloudchipr_state()
        last_through = persisted.get("last_backfill_through_date")
        if last_through:
            try:
                start_date = (
                    datetime.strptime(last_through, "%Y-%m-%d").date()
                    + timedelta(days=1)
                )
            except ValueError:
                start_date = None
        if start_date is None:
            start_date = await _get_earliest_daily_spend_date()
    if start_date is None:
        raise HTTPException(
            status_code=400,
            detail={
                "error": (
                    "No start_date supplied and no daily-spend rows exist to "
                    "infer one. Specify start_date explicitly."
                )
            },
        )

    if start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail={
                "error": (
                    f"start_date ({start_date}) must be on or before "
                    f"end_date ({end_date})."
                )
            },
        )

    result = cloudchipr_backfill.start_backfill(start_date, end_date)
    if result["already_running"]:
        return CloudchiprBackfillStartResponse(
            message="Cloudchipr backfill already running",
            job_id=result["job_id"],
            already_running=True,
        )

    verbose_proxy_logger.info(
        "Cloudchipr backfill started: job_id=%s range=%s → %s",
        result["job_id"],
        start_date.isoformat(),
        end_date.isoformat(),
    )
    return CloudchiprBackfillStartResponse(
        message="Cloudchipr backfill started",
        job_id=result["job_id"],
        already_running=False,
    )


@router.get(
    "/cloudchipr/backfill/status",
    tags=["Cloudchipr"],
    dependencies=[Depends(user_api_key_auth)],
    response_model=CloudchiprBackfillStatus,
)
async def get_cloudchipr_backfill_status(
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),
):
    """
    Return the current backfill status plus persisted "last completed" state.

    Only admin users can view the backfill status.
    """
    from litellm.integrations.cloudchipr import backfill as cloudchipr_backfill

    if user_api_key_dict.user_role != LitellmUserRoles.PROXY_ADMIN:
        raise HTTPException(
            status_code=403,
            detail={"error": CommonProxyErrors.not_allowed_access.value},
        )

    runtime = cloudchipr_backfill.get_status()
    persisted = await _get_cloudchipr_state()

    return CloudchiprBackfillStatus(
        **runtime,
        last_backfill_completed_at=persisted.get("last_backfill_completed_at"),
        last_backfill_through_date=persisted.get("last_backfill_through_date"),
    )
