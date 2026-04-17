"""
Test the Cloudchipr dry run endpoint functionality
"""

import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import polars as pl
import pytest

sys.path.insert(0, os.path.abspath("../../../.."))

from litellm.integrations.cloudchipr.cloudchipr import CloudchiprLogger


class TestCloudchiprDryRunEndpoint:
    """Test suite for Cloudchipr dry run endpoint functionality."""

    @pytest.mark.asyncio
    async def test_dry_run_export_usage_data_returns_data(self):
        """
        Test that dry_run_export_usage_data returns expected data structure
        instead of just logging to console.
        """
        logger = CloudchiprLogger()

        mock_usage_data = pl.DataFrame(
            {
                "date": ["2025-01-19", "2025-01-20"],
                "model": ["gpt-4", "gpt-3.5-turbo"],
                "custom_llm_provider": ["openai", "openai"],
                "team_id": ["team1", "team2"],
                "team_alias": ["Team One", "Team Two"],
                "api_key_alias": ["key1", "key2"],
                "user_email": ["one@example.com", None],
                "prompt_tokens": [100, 200],
                "completion_tokens": [50, 100],
                "spend": [0.01, 0.02],
                "successful_requests": [1, 2],
            }
        )

        mock_transformed_data = pl.DataFrame(
            {
                "time/usage_start": [
                    "2025-01-19T00:00:00Z",
                    "2025-01-20T00:00:00Z",
                ],
                "cost/cost": [0.01, 0.02],
                "usage/amount": [150, 300],
                "resource/service": ["openai", "openai"],
                "resource/account": ["litellm", "litellm"],
                "resource/region": ["cross-region", "cross-region"],
                "resource/id": ["gpt-4", "gpt-3.5-turbo"],
                "tag:team_id": ["team1", "team2"],
                "tag:team_alias": ["Team One", "Team Two"],
                "tag:api_key_alias": ["key1", "key2"],
                "tag:user_email": ["one@example.com", "N/A"],
            }
        )

        with (
            patch(
                "litellm.integrations.cloudchipr.database.LiteLLMDatabase"
            ) as mock_db_class,
            patch(
                "litellm.integrations.cloudchipr.transform.CloudchiprTransformer"
            ) as mock_transformer_class,
        ):
            mock_db = AsyncMock()
            mock_db.get_usage_data.return_value = mock_usage_data
            mock_db_class.return_value = mock_db

            mock_transformer = MagicMock()
            mock_transformer.transform.return_value = mock_transformed_data
            mock_transformer_class.return_value = mock_transformer

            result = await logger.dry_run_export_usage_data(limit=1000)

            assert isinstance(result, dict)
            assert "usage_data" in result
            assert "transformed_data" in result
            assert "summary" in result

            assert isinstance(result["usage_data"], list)
            assert len(result["usage_data"]) == 2
            assert result["usage_data"][0]["model"] == "gpt-4"
            assert result["usage_data"][1]["model"] == "gpt-3.5-turbo"

            assert isinstance(result["transformed_data"], list)
            assert len(result["transformed_data"]) == 2
            assert result["transformed_data"][0]["cost/cost"] == 0.01
            assert result["transformed_data"][1]["cost/cost"] == 0.02
            assert result["transformed_data"][0]["tag:user_email"] == "one@example.com"

            summary = result["summary"]
            assert summary["total_records"] == 2
            assert summary["total_cost"] == 0.03
            assert summary["total_tokens"] == 450  # 150 + 300
            assert summary["unique_accounts"] == 1
            assert summary["unique_services"] == 1

    @pytest.mark.asyncio
    async def test_dry_run_export_usage_data_empty_data(self):
        """
        Test that dry_run_export_usage_data handles empty data gracefully.
        """
        logger = CloudchiprLogger()

        mock_empty_data = pl.DataFrame()

        with patch(
            "litellm.integrations.cloudchipr.database.LiteLLMDatabase"
        ) as mock_db_class:
            mock_db = AsyncMock()
            mock_db.get_usage_data.return_value = mock_empty_data
            mock_db_class.return_value = mock_db

            result = await logger.dry_run_export_usage_data(limit=1000)

            assert isinstance(result, dict)
            assert result["usage_data"] == []
            assert result["transformed_data"] == []
            assert result["summary"]["total_records"] == 0
            assert result["summary"]["total_cost"] == 0
            assert result["summary"]["total_tokens"] == 0
