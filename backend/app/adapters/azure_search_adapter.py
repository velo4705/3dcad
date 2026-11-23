"""Optional Azure AI Search adapter stub.

Local retrieval uses SQLite FTS5; this adapter is intentionally inert unless the
optional Azure Search environment variables are present. It is not required by the POC.
"""

from __future__ import annotations

from typing import Any

from app.core.config import Settings, settings


class AzureSearchAdapter:
    def __init__(self, config: Settings | None = None) -> None:
        config = config or settings
        self.configured = config.is_azure_search_configured
        self.index = config.azure_search_index or ""

    def search(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        """Stub: returns no results locally; intentionally does not contact Azure."""
        return []
