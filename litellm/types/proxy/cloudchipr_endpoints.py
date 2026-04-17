"""
Cloudchipr endpoint types for LiteLLM Proxy
"""

from datetime import datetime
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
