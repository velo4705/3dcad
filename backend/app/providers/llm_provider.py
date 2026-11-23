"""LLM provider abstraction.

The local provider is deterministic, offline and requires no credentials. The Azure
provider is only ever constructed when the required environment variables are set.
"""

from __future__ import annotations

from typing import Literal, Protocol

from app.core.config import Settings, settings


class LLMProvider(Protocol):
    mode: Literal["local-demo", "azure"]

    def synthesize(self, question: str, facts: list[str], hypotheses: list[str], actions: list[str]) -> str:
        """Compose an answer using only the supplied grounded material."""


class LocalDeterministicProvider:
    """Compose an answer by arranging retrieved facts — no free generation."""

    mode: Literal["local-demo", "azure"] = "local-demo"

    def synthesize(self, question: str, facts: list[str], hypotheses: list[str], actions: list[str]) -> str:
        sections = ["Grounded answer (local demo knowledge base):", ""]
        if facts:
            sections.append("Sourced facts:")
            sections.extend(f"- {fact}" for fact in facts[:5])
            sections.append("")
        if hypotheses:
            sections.append("Diagnostic hypotheses (to verify, not confirmed faults):")
            sections.extend(f"- {item}" for item in hypotheses)
            sections.append("")
        if actions:
            sections.append("Suggested actions from the documentation:")
            sections.extend(f"- {item}" for item in actions[:4])
            sections.append("")
        sections.append(
            "Every statement above is drawn from the retrieved local documents. "
            "Verify against the latest approved manual before performing work. (Demo data)"
        )
        return "\n".join(sections)


class AzureOpenAIProvider:
    """Optional Azure OpenAI synthesis; never constructed without configuration."""

    mode: Literal["local-demo", "azure"] = "azure"

    def __init__(self, config: Settings) -> None:
        if not config.is_azure_configured:
            raise ValueError("Azure OpenAI is not configured")
        try:
            from openai import AzureOpenAI
        except ImportError as exc:  # pragma: no cover - depends on optional dependency
            raise RuntimeError("openai SDK is required for Azure mode") from exc

        self._client = AzureOpenAI(
            azure_endpoint=config.azure_openai_endpoint or "",
            api_key=config.azure_openai_api_key or "",
            api_version=config.azure_openai_api_version,
        )
        self._deployment = config.azure_openai_deployment or ""

    def synthesize(self, question: str, facts: list[str], hypotheses: list[str], actions: list[str]) -> str:
        material = "\n".join(
            ["FACTS:"] + facts + ["HYPOTHESES:"] + hypotheses + ["ACTIONS:"] + actions
        )
        system = (
            "You are a manufacturing copilot. Answer using ONLY the supplied material. "
            "Never invent citations, facts, or part numbers. If the material is insufficient, "
            "say so. Keep the answer under 200 words."
        )
        response = self._client.chat.completions.create(
            model=self._deployment,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": f"Question: {question}\n\nMaterial:\n{material}"},
            ],
            temperature=0,
        )
        return (response.choices[0].message.content or "").strip()  # pragma: no cover - network


def get_provider(config: Settings | None = None) -> LLMProvider:
    """Return the configured provider, defaulting to the offline local provider."""
    config = config or settings
    if config.is_azure_configured:
        return AzureOpenAIProvider(config)
    return LocalDeterministicProvider()
