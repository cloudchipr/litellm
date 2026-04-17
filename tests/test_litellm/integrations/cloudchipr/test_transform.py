import os
import sys
from datetime import datetime
from unittest.mock import patch

import polars as pl
import pytest

sys.path.insert(0, os.path.abspath("../../../.."))

from litellm.integrations.cloudchipr.transform import CloudchiprTransformer
from litellm.types.integrations.cloudchipr import CloudchiprRecord


class TestCloudchiprTransformer:
    """Test suite for CloudchiprTransformer class."""

    def test_transform_empty_dataframe(self):
        """Test transform method with empty DataFrame."""
        transformer = CloudchiprTransformer()
        empty_df = pl.DataFrame()

        result = transformer.transform(empty_df)

        assert result.is_empty()
        assert isinstance(result, pl.DataFrame)

    def test_transform_with_zero_successful_requests(self):
        """Test transform method filters out records with zero successful_requests."""
        transformer = CloudchiprTransformer()
        data = pl.DataFrame(
            {
                "date": ["2025-01-19"],
                "successful_requests": [0],
                "spend": [10.0],
                "model": ["gpt-4"],
            }
        )

        result = transformer.transform(data)

        assert result.is_empty()

    def test_transform_with_valid_data(self):
        """Test transform method with valid data."""
        transformer = CloudchiprTransformer()
        with patch.object(transformer, "_create_record") as mock_create:
            mock_create.return_value = CloudchiprRecord({"test": "data"})

            data = pl.DataFrame(
                {
                    "date": ["2025-01-19"],
                    "successful_requests": [5],
                    "spend": [10.0],
                    "model": ["gpt-4"],
                }
            )

            result = transformer.transform(data)

            assert len(result) == 1
            mock_create.assert_called_once()

    def test_transform_handles_errors_gracefully(self):
        """Test transform method handles record creation failures gracefully."""
        transformer = CloudchiprTransformer()
        with patch.object(transformer, "_create_record") as mock_create:
            mock_create.side_effect = Exception("Transformation failed")

            data = pl.DataFrame(
                {
                    "date": ["2025-01-19"],
                    "successful_requests": [5],
                    "spend": [10.0],
                    "model": ["gpt-4"],
                }
            )

            result = transformer.transform(data)

            assert result.is_empty()

    def test_create_record(self):
        """Test _create_record method with valid row data."""
        transformer = CloudchiprTransformer()

        row = {
            "date": "2025-01-19",
            "spend": 10.5,
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "model": "gpt-4",
            "model_group": "openai",
            "custom_llm_provider": "openai",
            "api_key": "sk-test123",
            "api_requests": 5,
            "successful_requests": 5,
            "failed_requests": 0,
        }

        result = transformer._create_record(row)

        assert isinstance(result, CloudchiprRecord)
        assert result["cost/cost"] == 10.5
        assert result["usage/amount"] == 150  # 100 + 50
        assert result["usage/units"] == "tokens"
        assert "cloudchipr:litellm:openai:" in result["resource/id"]

    def test_create_record_adds_user_email_tag(self):
        """Test that user_email field is emitted as a tag when present."""
        transformer = CloudchiprTransformer()

        row = {
            "date": "2025-01-19",
            "spend": 1.0,
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "model": "gpt-4",
            "api_key": "sk-useremail",
            "team_id": "team-123",
            "team_alias": "Dev Team",
            "user_email": "user@example.com",
        }

        result = transformer._create_record(row)

        assert result["tag:user_email"] == "user@example.com"

    def test_create_record_omits_empty_user_email(self):
        """Test that empty user_email values are not added as tags."""
        transformer = CloudchiprTransformer()

        row = {
            "date": "2025-01-19",
            "spend": 1.0,
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "model": "gpt-4",
            "api_key": "sk-useremail",
            "team_id": "team-123",
            "team_alias": "Dev Team",
            "user_email": None,
        }

        result = transformer._create_record(row)

        assert "tag:user_email" not in result

    def test_create_record_minimal_data(self):
        """Test _create_record method with minimal row data."""
        transformer = CloudchiprTransformer()

        row = {
            "date": "2025-01-19",
            "spend": 0.0,
        }

        result = transformer._create_record(row)

        assert isinstance(result, CloudchiprRecord)
        assert result["cost/cost"] == 0.0
        assert result["usage/amount"] == 0
        assert result["usage/units"] == "tokens"

    def test_build_resource_id(self):
        """Test _build_resource_id method."""
        transformer = CloudchiprTransformer()

        result = transformer._build_resource_id("gpt-4", "openai", "team-123")
        assert result == "cloudchipr:litellm:openai:team-123:gpt-4"

        result_no_team = transformer._build_resource_id("gpt-4", "openai", None)
        assert result_no_team == "cloudchipr:litellm:openai:unknown:gpt-4"

    def test_parse_date_with_valid_string(self):
        """Test _parse_date method with valid date string."""
        transformer = CloudchiprTransformer()

        result = transformer._parse_date("2025-01-19")

        assert isinstance(result, datetime)
        assert result.year == 2025
        assert result.month == 1
        assert result.day == 19

    def test_parse_date_with_datetime_object(self):
        """Test _parse_date method with datetime object."""
        transformer = CloudchiprTransformer()
        dt = datetime(2025, 1, 19)

        result = transformer._parse_date(dt)

        assert result == dt

    def test_parse_date_with_none(self):
        """Test _parse_date method with None."""
        transformer = CloudchiprTransformer()

        result = transformer._parse_date(None)

        assert result is None

    def test_parse_date_with_invalid_string(self):
        """Test _parse_date method with invalid date string."""
        transformer = CloudchiprTransformer()

        result = transformer._parse_date("invalid-date")

        assert result is None

    def test_parse_date_with_iso_format(self):
        """Test _parse_date method with ISO format string."""
        transformer = CloudchiprTransformer()

        result = transformer._parse_date("2025-01-19T10:30:00Z")

        assert isinstance(result, datetime)
        assert result.year == 2025
