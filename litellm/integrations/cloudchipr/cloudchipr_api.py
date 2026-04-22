"""Output module for streaming usage data to Cloudchipr API."""

import zoneinfo
from datetime import datetime, timezone
from typing import Any, Optional, Union

import httpx
import polars as pl

from litellm._logging import verbose_logger


class CloudchiprStreamer:
    """Stream usage data to Cloudchipr API with proper batching and timezone handling."""

    def __init__(
        self,
        api_key: str,
        connection_id: str,
        user_timezone: Optional[str] = None,
    ):
        """Initialize Cloudchipr streamer with credentials."""
        self.api_key = api_key
        self.connection_id = connection_id
        # self.base_url = "https://api.cloudchipr.com"
        self.base_url = "https://mock-api.cloudchipr.dev"

        # Set timezone - default to UTC
        self.user_timezone: Union[zoneinfo.ZoneInfo, timezone]
        if user_timezone:
            try:
                self.user_timezone = zoneinfo.ZoneInfo(user_timezone)
            except zoneinfo.ZoneInfoNotFoundError:
                verbose_logger.warning("Cloudchipr: Unknown timezone '%s', using UTC", user_timezone)
                self.user_timezone = timezone.utc
        else:
            self.user_timezone = timezone.utc

    async def send_batched(
        self, data: pl.DataFrame, operation: str = "replace_hourly"
    ) -> None:
        """Send usage data in daily batches to Cloudchipr API (async)."""
        if data.is_empty():
            verbose_logger.debug("Cloudchipr: No data to send")
            return

        # Group data by date and send each day as a batch
        daily_batches = self._group_by_date(data)

        if not daily_batches:
            verbose_logger.debug("Cloudchipr: No valid daily batches to send")
            return

        verbose_logger.debug(
            "Cloudchipr: Sending %d daily batch(es) with operation '%s'",
            len(daily_batches),
            operation,
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            for batch_date, batch_data in daily_batches.items():
                await self._send_daily_batch(client, batch_date, batch_data, operation)

    def _group_by_date(self, data: pl.DataFrame) -> dict[str, pl.DataFrame]:
        """Group data by date, converting to UTC and validating dates."""
        daily_batches: dict[str, list[dict[str, Any]]] = {}

        # Ensure we have the required columns
        if "time/usage_start" not in data.columns:
            verbose_logger.error("Cloudchipr: Missing 'time/usage_start' column for date grouping")
            return {}

        timestamp_str: Optional[str] = None
        for row in data.iter_rows(named=True):
            try:
                timestamp_str = row.get("time/usage_start")
                if not timestamp_str:
                    continue

                dt = self._parse_and_convert_timestamp(timestamp_str)
                batch_date = dt.strftime("%Y-%m-%d")

                if batch_date not in daily_batches:
                    daily_batches[batch_date] = []

                daily_batches[batch_date].append(row)

            except Exception as e:
                verbose_logger.warning(
                    "Cloudchipr: Could not process timestamp '%s': %s",
                    timestamp_str,
                    e,
                )
                continue

        return {date_key: pl.DataFrame(records) for date_key, records in daily_batches.items() if records}

    def _parse_and_convert_timestamp(self, timestamp_str: str) -> datetime:
        """Parse timestamp string and convert to UTC."""
        try:
            if timestamp_str.endswith("Z"):
                dt = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            elif "+" in timestamp_str[10:] or ("-" in timestamp_str[10:] and "T" in timestamp_str):
                dt = datetime.fromisoformat(timestamp_str)
            else:
                dt = datetime.fromisoformat(timestamp_str)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=self.user_timezone)

            return dt.astimezone(timezone.utc)

        except ValueError as e:
            raise ValueError(f"Could not parse timestamp '{timestamp_str}': {e}")

    async def _send_daily_batch(
        self,
        client: httpx.AsyncClient,
        batch_date: str,
        batch_data: pl.DataFrame,
        operation: str,
    ) -> None:
        """Send a single daily batch to Cloudchipr API."""
        if batch_data.is_empty():
            return

        headers = {
            "x-api-key": self.api_key,
            "Content-Type": "application/json",
        }

        url = f"{self.base_url}/v1/connections/{self.connection_id}/usage"

        payload = self._prepare_batch_payload(batch_date, batch_data, operation)

        try:
            verbose_logger.debug(
                "Cloudchipr: Sending batch for %s (%d records)",
                batch_date,
                len(batch_data),
            )

            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()

            verbose_logger.debug(
                "Cloudchipr: Successfully sent batch for %s (%d records)",
                batch_date,
                len(batch_data),
            )

        except httpx.RequestError as e:
            verbose_logger.error("Cloudchipr: Network error sending batch for %s: %s", batch_date, e)
            raise
        except httpx.HTTPStatusError as e:
            verbose_logger.error(
                "Cloudchipr: HTTP error sending batch for %s: %s %s",
                batch_date,
                e.response.status_code,
                e.response.text,
            )
            raise

    def _prepare_batch_payload(self, batch_date: str, batch_data: pl.DataFrame, operation: str) -> dict[str, Any]:
        """Prepare batch payload for Cloudchipr API."""
        try:
            date_obj = datetime.strptime(batch_date, "%Y-%m-%d")
            month_str = date_obj.strftime("%Y-%m")
        except ValueError:
            month_str = datetime.now().strftime("%Y-%m")

        data_records = []
        for row in batch_data.iter_rows(named=True):
            record = self._convert_to_api_format(row)
            if record:
                data_records.append(record)

        return {"month": month_str, "operation": operation, "data": data_records}

    def _convert_to_api_format(self, row: dict[str, Any]) -> Optional[dict[str, Any]]:
        """Convert a record row to Cloudchipr API format."""
        try:
            api_record = {}

            for key, value in row.items():
                if value is not None:
                    if isinstance(value, (int, float)):
                        if isinstance(value, float):
                            api_record[key] = f"{value:.10f}".rstrip("0").rstrip(".")
                        else:
                            api_record[key] = str(value)
                    else:
                        api_record[key] = value

            if "time/usage_start" in api_record:
                api_record["time/usage_start"] = self._ensure_utc_timestamp(api_record["time/usage_start"])

            return api_record

        except Exception as e:
            verbose_logger.warning("Cloudchipr: Could not convert record to API format: %s", e)
            return None

    def _ensure_utc_timestamp(self, timestamp_str: str) -> str:
        """Ensure timestamp is in UTC format for API."""
        if not timestamp_str:
            return datetime.now(timezone.utc).isoformat()

        try:
            dt = self._parse_and_convert_timestamp(timestamp_str)
            return dt.isoformat().replace("+00:00", "Z")
        except Exception:
            return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
