import asyncio
import os
from datetime import datetime
from typing import TYPE_CHECKING, Any, List, Optional, cast

import litellm
from litellm._logging import verbose_logger
from litellm.constants import CLOUDCHIPR_EXPORT_INTERVAL_MINUTES
from litellm.integrations.custom_logger import CustomLogger

if TYPE_CHECKING:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
else:
    AsyncIOScheduler = Any


class CloudchiprLogger(CustomLogger):
    """
    Cloudchipr Logger for exporting LiteLLM usage data to Cloudchipr API.

    Environment Variables:
        CLOUDCHIPR_API_KEY: Cloudchipr API key for authentication
        CLOUDCHIPR_CONNECTION_ID: Cloudchipr connection ID for data submission
        CLOUDCHIPR_TIMEZONE: Timezone for date handling (default: UTC)
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        connection_id: Optional[str] = None,
        timezone: Optional[str] = None,
        **kwargs,
    ):
        """Initialize Cloudchipr logger with configuration from parameters or environment variables."""
        super().__init__(**kwargs)

        self.api_key = api_key or os.getenv("CLOUDCHIPR_API_KEY")
        self.connection_id = connection_id or os.getenv("CLOUDCHIPR_CONNECTION_ID")
        self.timezone = timezone or os.getenv("CLOUDCHIPR_TIMEZONE", "UTC")
        verbose_logger.debug(
            "Cloudchipr Logger initialized with connection ID: %s, timezone: %s",
            self.connection_id,
            self.timezone,
        )

    async def initialize_cloudchipr_export_job(self):
        """
        Handler for initializing Cloudchipr export job.

        Runs when Cloudchipr logger starts up.

        - If redis cache is available, we use the pod lock manager to acquire a lock and export the data.
            - Ensures only one pod exports the data at a time.
        - If redis cache is not available, we export the data directly.
        """
        from litellm.constants import CLOUDCHIPR_EXPORT_USAGE_DATA_JOB_NAME
        from litellm.proxy.proxy_server import proxy_logging_obj

        pod_lock_manager = proxy_logging_obj.db_spend_update_writer.pod_lock_manager

        verbose_logger.info("Cloudchipr: scheduled export job fired")

        if pod_lock_manager and pod_lock_manager.redis_cache:
            if await pod_lock_manager.acquire_lock(
                cronjob_id=CLOUDCHIPR_EXPORT_USAGE_DATA_JOB_NAME
            ):
                try:
                    await self._hourly_usage_data_export()
                finally:
                    await pod_lock_manager.release_lock(
                        cronjob_id=CLOUDCHIPR_EXPORT_USAGE_DATA_JOB_NAME
                    )
            else:
                verbose_logger.info(
                    "Cloudchipr: skipping scheduled export — pod lock held by another pod"
                )
        else:
            await self._hourly_usage_data_export()

    async def _hourly_usage_data_export(self):
        """
        Exports the hourly usage data to Cloudchipr.

        Start time: 2x interval ago (safety margin for restarts)
        End time: current time
        """
        from datetime import timedelta, timezone

        from litellm.constants import CLOUDCHIPR_MAX_FETCHED_DATA_RECORDS

        current_time_utc = datetime.now(timezone.utc)
        start_time_utc = current_time_utc - timedelta(
            minutes=CLOUDCHIPR_EXPORT_INTERVAL_MINUTES * 2
        )
        await self.export_usage_data(
            limit=CLOUDCHIPR_MAX_FETCHED_DATA_RECORDS,
            operation="replace_hourly",
            start_time_utc=start_time_utc,
            end_time_utc=current_time_utc,
        )

    async def export_usage_data(
        self,
        limit: Optional[int] = None,
        operation: str = "replace_hourly",
        start_time_utc: Optional[datetime] = None,
        end_time_utc: Optional[datetime] = None,
        usage_date: Optional[str] = None,
    ):
        """
        Exports the usage data to Cloudchipr.

        - Reads data from the DB
        - Transforms the data to the Cloudchipr format
        - Sends the data to Cloudchipr

        Args:
            limit: Optional limit on number of records to export
            operation: Operation type ("replace_hourly" or "sum")
            start_time_utc / end_time_utc: filter rows by ``dus.updated_at``
                (used by the rolling scheduled export).
            usage_date: YYYY-MM-DD; filter rows by ``dus.date`` for a specific
                UTC usage day (used by the historical backfill).
        """
        from litellm.integrations.cloudchipr.cloudchipr_api import CloudchiprStreamer
        from litellm.integrations.cloudchipr.database import LiteLLMDatabase
        from litellm.integrations.cloudchipr.transform import CloudchiprTransformer

        try:
            verbose_logger.debug("Cloudchipr Logger: Starting usage data export")

            if not self.api_key or not self.connection_id:
                raise ValueError(
                    "Cloudchipr configuration missing. Please set CLOUDCHIPR_API_KEY and CLOUDCHIPR_CONNECTION_ID environment variables."
                )

            database = LiteLLMDatabase()
            verbose_logger.debug("Cloudchipr Logger: Loading usage data from database")
            data = await database.get_usage_data(
                limit=limit,
                start_time_utc=start_time_utc,
                end_time_utc=end_time_utc,
                usage_date=usage_date,
            )

            if data.is_empty():
                verbose_logger.info(
                    "Cloudchipr Logger: no rows in DB window [%s, %s] — skipping export",
                    start_time_utc,
                    end_time_utc,
                )
                return

            verbose_logger.debug("Cloudchipr Logger: Processing %d records", len(data))

            transformer = CloudchiprTransformer()
            transformed_data = transformer.transform(data)

            if transformed_data.is_empty():
                verbose_logger.warning(
                    "Cloudchipr Logger: No valid data after transformation"
                )
                return

            streamer = CloudchiprStreamer(
                api_key=self.api_key,
                connection_id=self.connection_id,
                user_timezone=self.timezone,
            )

            verbose_logger.debug(
                "Cloudchipr Logger: Transmitting %d records to Cloudchipr",
                len(transformed_data),
            )
            await streamer.send_batched(transformed_data, operation=operation)

            verbose_logger.debug(
                "Cloudchipr Logger: Successfully exported %d records to Cloudchipr",
                len(transformed_data),
            )

        except Exception as e:
            verbose_logger.error(
                "Cloudchipr Logger: Error exporting usage data: %s", str(e)
            )
            raise

    async def dry_run_export_usage_data(self, limit: Optional[int] = None):
        """
        Returns the data that would be exported to Cloudchipr without actually sending it.

        Args:
            limit: Limit number of records to display. Treats ``None`` as the
                documented default of 10000 so admin UI callers that forward an
                absent request field cannot trigger an unbounded DB read.

        Returns:
            dict: Contains usage_data, transformed_data, and summary statistics
        """
        from litellm.integrations.cloudchipr.database import LiteLLMDatabase
        from litellm.integrations.cloudchipr.transform import CloudchiprTransformer

        if limit is None:
            limit = 10000

        try:
            verbose_logger.debug("Cloudchipr Logger: Starting dry run export")

            database = LiteLLMDatabase()
            verbose_logger.debug("Cloudchipr Logger: Loading usage data for dry run")
            data = await database.get_usage_data(limit=limit)

            if data.is_empty():
                verbose_logger.warning("Cloudchipr Dry Run: No usage data found")
                return {
                    "usage_data": [],
                    "transformed_data": [],
                    "summary": {
                        "total_records": 0,
                        "total_cost": 0,
                        "total_tokens": 0,
                        "unique_accounts": 0,
                        "unique_services": 0,
                    },
                }

            verbose_logger.debug(
                "Cloudchipr Dry Run: Processing %d records...", len(data)
            )

            usage_data_sample = data.head(50).to_dicts()

            transformer = CloudchiprTransformer()
            transformed_data = transformer.transform(data)

            if transformed_data.is_empty():
                verbose_logger.warning(
                    "Cloudchipr Dry Run: No valid data after transformation"
                )
                return {
                    "usage_data": usage_data_sample,
                    "transformed_data": [],
                    "summary": {
                        "total_records": len(usage_data_sample),
                        "total_cost": sum(
                            row.get("spend", 0) for row in usage_data_sample
                        ),
                        "total_tokens": sum(
                            row.get("prompt_tokens", 0)
                            + row.get("completion_tokens", 0)
                            for row in usage_data_sample
                        ),
                        "unique_accounts": 0,
                        "unique_services": 0,
                    },
                }

            transformed_data_dict = transformed_data.to_dicts()

            total_cost = sum(
                record.get("cost/cost", 0) for record in transformed_data_dict
            )
            unique_accounts = len(
                set(
                    record.get("resource/account", "")
                    for record in transformed_data_dict
                    if record.get("resource/account")
                )
            )
            unique_services = len(
                set(
                    record.get("resource/service", "")
                    for record in transformed_data_dict
                    if record.get("resource/service")
                )
            )
            total_tokens = sum(
                record.get("usage/amount", 0) for record in transformed_data_dict
            )

            verbose_logger.debug(
                "Cloudchipr Logger: Dry run completed for %d records",
                len(transformed_data),
            )

            return {
                "usage_data": usage_data_sample,
                "transformed_data": transformed_data_dict,
                "summary": {
                    "total_records": len(transformed_data_dict),
                    "total_cost": total_cost,
                    "total_tokens": total_tokens,
                    "unique_accounts": unique_accounts,
                    "unique_services": unique_services,
                },
            }

        except Exception as e:
            verbose_logger.error(
                "Cloudchipr Logger: Error in dry run export: %s", str(e)
            )
            raise

    @staticmethod
    async def init_cloudchipr_background_job(scheduler: AsyncIOScheduler):
        """
        Initialize the Cloudchipr background job.

        Starts the background job that exports the usage data to Cloudchipr every hour.
        """
        from litellm.constants import (
            CLOUDCHIPR_EXPORT_INTERVAL_MINUTES,
            CLOUDCHIPR_EXPORT_USAGE_DATA_JOB_NAME,
        )
        from litellm.integrations.custom_logger import CustomLogger

        cloudchipr_loggers: List[CustomLogger] = (
            litellm.logging_callback_manager.get_custom_loggers_for_type(
                callback_type=CloudchiprLogger
            )
        )
        verbose_logger.info(
            "Cloudchipr: found %s registered logger(s)", len(cloudchipr_loggers)
        )
        if len(cloudchipr_loggers) > 0:
            cloudchipr_logger = cast(CloudchiprLogger, cloudchipr_loggers[0])
            verbose_logger.info(
                "Cloudchipr: scheduling export cron job every %s minutes (id=%s)",
                CLOUDCHIPR_EXPORT_INTERVAL_MINUTES,
                CLOUDCHIPR_EXPORT_USAGE_DATA_JOB_NAME,
            )
            scheduler.add_job(
                cloudchipr_logger.initialize_cloudchipr_export_job,
                "interval",
                minutes=CLOUDCHIPR_EXPORT_INTERVAL_MINUTES,
                id=CLOUDCHIPR_EXPORT_USAGE_DATA_JOB_NAME,
                replace_existing=True,
            )
            verbose_logger.info(
                "Cloudchipr: triggering immediate export so pipeline is exercised "
                "without waiting for the first scheduled interval"
            )
            asyncio.create_task(cloudchipr_logger.initialize_cloudchipr_export_job())
        else:
            verbose_logger.warning(
                "Cloudchipr: no CloudchiprLogger registered — scheduled export will not run. "
                "Configure via /cloudchipr/init or add 'cloudchipr' to litellm.callbacks."
            )
