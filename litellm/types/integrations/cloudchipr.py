from typing import Any, Dict


class CloudchiprRecord(Dict[str, Any]):
    """Cloudchipr usage record structure.

    This class represents a usage record that is created from LiteLLM usage data
    for Cloudchipr integration. Since field names may contain forward slashes
    (e.g., 'time/usage_start', 'cost/cost'), we use a Dict base class rather
    than TypedDict to accommodate the special characters in field names.

    Expected fields:
    - time/usage_start: ISO-formatted UTC datetime (Optional[str])
    - cost/cost: Billed cost (float)
    - resource/id: Resource identifier constructed from model + provider + team (str)
    - usage/amount: Numeric value of tokens consumed (int)
    - usage/units: Description of units, e.g., 'tokens' (str)
    - resource/service: Model group (str)
    - resource/account: api_key_alias|api_key_prefix (str)
    - resource/region: Region identifier, e.g., 'cross-region' (str)
    - resource/provider: LLM provider (str)
    - resource/team_id: Team ID (str)
    - lineitem/type: Standard usage line item, e.g., 'Usage' (str)
    - tag:provider: Provider name (str)
    - tag:model: Model name (str)
    - tag:team_id: Team ID (Optional[str])
    - tag:team_alias: Team alias (Optional[str])
    - tag:user_email: User email (Optional[str])
    - tag:api_key_alias: API key alias (Optional[str])
    - tag:{key}: Various tags for dimensions and metrics (Optional[str])
    """

    pass


# Type alias for better readability in function signatures
CloudchiprRecordDict = Dict[str, Any]
