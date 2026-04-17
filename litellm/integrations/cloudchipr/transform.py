"""Transform LiteLLM data to Cloudchipr usage record format."""

from datetime import datetime
from typing import Any, Optional

import polars as pl

from litellm.types.integrations.cloudchipr import CloudchiprRecord


class CloudchiprTransformer:
    """Transform LiteLLM usage data to Cloudchipr record format."""

    def transform(self, data: pl.DataFrame) -> pl.DataFrame:
        """Transform LiteLLM data to Cloudchipr format, dropping records with zero successful_requests."""
        if data.is_empty():
            return pl.DataFrame()

        # Filter out records with zero successful_requests first
        original_count = len(data)
        if "successful_requests" in data.columns:
            filtered_data = data.filter(pl.col("successful_requests") > 0)
            zero_requests_dropped = original_count - len(filtered_data)
        else:
            filtered_data = data
            zero_requests_dropped = 0

        records = []
        error_count = 0
        filtered_count = len(filtered_data)

        for row in filtered_data.iter_rows(named=True):
            try:
                record = self._create_record(row)
                records.append(record)
            except Exception:
                error_count += 1
                continue

        from litellm._logging import verbose_logger

        if zero_requests_dropped > 0:
            verbose_logger.debug(
                "Cloudchipr: Dropped %d of %d records with zero successful_requests",
                zero_requests_dropped,
                original_count,
            )

        if error_count > 0:
            verbose_logger.debug(
                "Cloudchipr: Dropped %d of %d filtered records due to transformation errors",
                error_count,
                filtered_count,
            )

        if len(records) > 0:
            verbose_logger.debug(
                "Cloudchipr: Successfully transformed %d records", len(records)
            )

        return pl.DataFrame(records)

    def _create_record(self, row: dict[str, Any]) -> CloudchiprRecord:
        """Create a single Cloudchipr record from LiteLLM daily spend row."""

        # Parse date (daily spend tables use date strings like '2025-04-19')
        usage_date = self._parse_date(row.get("date"))

        # Calculate total tokens
        prompt_tokens = int(row.get("prompt_tokens", 0))
        completion_tokens = int(row.get("completion_tokens", 0))
        total_tokens = prompt_tokens + completion_tokens

        # Build resource identifier
        model = str(row.get("model", ""))
        provider = str(row.get("custom_llm_provider", "unknown"))
        team_id = row.get("team_id")
        team_alias = row.get("team_alias")
        user_email = row.get("user_email")

        resource_id = self._build_resource_id(model, provider, team_id)

        # Build resource/account as concat of api_key_alias and api_key_prefix
        api_key_hash = str(row.get("api_key", ""))[:8]
        api_key_alias = row.get("api_key_alias")
        resource_account = (
            f"{api_key_alias}|{api_key_hash}" if api_key_alias else api_key_hash
        )

        record = {
            # Required fields
            "time/usage_start": usage_date.isoformat() if usage_date else None,
            "cost/cost": float(row.get("spend", 0.0)),
            "resource/id": resource_id,
            # Usage metrics
            "usage/amount": total_tokens,
            "usage/units": "tokens",
            # Resource fields
            "resource/service": str(row.get("model_group", "")),
            "resource/account": resource_account,
            "resource/region": "cross-region",
            "resource/provider": provider,
            "resource/team_id": str(team_id) if team_id else "",
            # Line item
            "lineitem/type": "Usage",
        }

        # Add tags for dimensions
        tags = {
            "model": model,
            "model_group": str(row.get("model_group", "")),
            "provider": provider,
            "api_key_prefix": api_key_hash,
            "api_key_alias": str(row.get("api_key_alias", "")),
            "team_id": str(team_id) if team_id else "",
            "team_alias": str(team_alias) if team_alias else "",
            "user_email": str(user_email) if user_email else "",
            "api_requests": str(row.get("api_requests", 0)),
            "successful_requests": str(row.get("successful_requests", 0)),
            "failed_requests": str(row.get("failed_requests", 0)),
            "cache_creation_tokens": str(row.get("cache_creation_input_tokens", 0)),
            "cache_read_tokens": str(row.get("cache_read_input_tokens", 0)),
        }

        for key, value in tags.items():
            if value and value != "N/A" and value != "unknown":
                record[f"tag:{key}"] = str(value)

        # Add token breakdown as tags if > 0
        if prompt_tokens > 0:
            record["tag:prompt_tokens"] = str(prompt_tokens)
        if completion_tokens > 0:
            record["tag:completion_tokens"] = str(completion_tokens)

        return CloudchiprRecord(record)

    def _build_resource_id(
        self, model: str, provider: str, team_id: Optional[str]
    ) -> str:
        """Build a resource identifier from model, provider, and team."""
        team_part = team_id if team_id else "unknown"
        return f"cloudchipr:litellm:{provider}:{team_part}:{model}"

    def _parse_date(self, date_str) -> Optional[datetime]:
        """Parse date string from daily spend tables (e.g., '2025-04-19')."""
        if date_str is None:
            return None

        if isinstance(date_str, datetime):
            return date_str

        if isinstance(date_str, str):
            try:
                # Parse date string and set to midnight UTC for daily aggregation
                return pl.Series([date_str]).str.to_datetime("%Y-%m-%d").item()
            except Exception:
                try:
                    # Fallback: try ISO format parsing
                    return pl.Series([date_str]).str.to_datetime().item()
                except Exception:
                    return None

        return None
