"""
Cloudchipr endpoint types for LiteLLM Proxy
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class CloudchiprInitRequest(BaseModel):
    """Request model for initializing Cloudchipr settings"""

    api_key: str = Field(..., description="Cloudchipr API key for authentication")
    connection_id: str = Field(
        ..., description="Cloudchipr connection ID for data submission"
    )
    timezone: str = Field(
        default="UTC", description="Timezone for date handling (default: UTC)"
    )


class CloudchiprInitResponse(BaseModel):
    """Response model for Cloudchipr initialization"""

    message: str
    status: str


class CloudchiprExportRequest(BaseModel):
    """Request model for Cloudchipr export operations"""

    limit: Optional[int] = Field(
        None, description="Optional limit on number of records to export"
    )
    operation: str = Field(
        default="replace_hourly",
        description="Cloudchipr operation type (replace_hourly or sum)",
    )
    start_time_utc: Optional[datetime] = Field(
        None, description="Start time for data export in UTC"
    )
    end_time_utc: Optional[datetime] = Field(
        None, description="End time for data export in UTC"
    )


class CloudchiprExportResponse(BaseModel):
    """Response model for Cloudchipr export operations"""

    message: str
    status: str
    records_exported: Optional[int] = None
    dry_run_data: Optional[Dict[str, Any]] = Field(
        None, description="Dry run data including usage data and transformed data"
    )
    summary: Optional[Dict[str, Any]] = Field(
        None, description="Summary statistics for dry run"
    )


class CloudchiprSettingsView(BaseModel):
    """Response model for viewing Cloudchipr settings with masked API key"""

    api_key_masked: Optional[str] = Field(
        None, description="Masked API key showing only first 4 and last 4 characters"
    )
    connection_id: Optional[str] = Field(
        None, description="Cloudchipr connection ID for data submission"
    )
    timezone: Optional[str] = Field(None, description="Timezone for date handling")
    status: Optional[str] = Field(None, description="Configuration status")


class CloudchiprSettingsUpdate(BaseModel):
    """Request model for updating Cloudchipr settings"""

    api_key: Optional[str] = Field(
        None, description="New Cloudchipr API key for authentication"
    )
    connection_id: Optional[str] = Field(
        None, description="New Cloudchipr connection ID for data submission"
    )
    timezone: Optional[str] = Field(None, description="New timezone for date handling")


class CloudchiprBackfillRequest(BaseModel):
    """Request model for Cloudchipr backfill operations"""

    start_date: Optional[date] = Field(
        None,
        description=(
            "Inclusive start date (YYYY-MM-DD) in UTC. Defaults to the day after "
            "last_backfill_through_date, or the earliest available daily-spend date "
            "if no previous backfill has completed."
        ),
    )
    end_date: Optional[date] = Field(
        None,
        description="Inclusive end date (YYYY-MM-DD) in UTC. Defaults to today.",
    )


class CloudchiprBackfillStartResponse(BaseModel):
    """Response model for kicking off a backfill job"""

    message: str
    job_id: str
    already_running: bool = False


class CloudchiprBackfillError(BaseModel):
    """A per-day error captured during a backfill run"""

    date: str
    error: str


class CloudchiprBackfillStatus(BaseModel):
    """Runtime + persisted status of the backfill pipeline"""

    status: str = Field(
        "idle",
        description="idle | running | completed | failed",
    )
    job_id: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    current_date: Optional[str] = None
    total_days: int = 0
    days_done: int = 0
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    errors: List[CloudchiprBackfillError] = Field(default_factory=list)
    last_backfill_completed_at: Optional[str] = None
    last_backfill_through_date: Optional[str] = None
