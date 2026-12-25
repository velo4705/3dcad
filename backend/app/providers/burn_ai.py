"""Optional AI second opinion on hand burns.

Runs against any OpenAI-compatible vision endpoint: a local Ollama /
llama.cpp / vLLM / LM Studio server (for example MedGemma or any other VLM),
or a hosted compatible API. Nothing here is a validated burn assessment; the
AI result is always shown next to - never instead of - the manual colour
analysis.
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any
from urllib.parse import urlparse

from app.core.config import Settings, settings

SEVERITIES = ("none", "mild", "moderate", "severe")
BURN_DEGREES = ("first", "second", "third", "indeterminate")

BASIS = (
    "optional VLM second opinion; colour and image heuristics are not a "
    "validated burn assessment and the AI cannot determine burn depth"
)

_SYSTEM = """You assist a forensic examiner who is documenting a hand burn.
You see one photograph of the hand, or a labelled 2x2 contact sheet of
rendered views of the same hand (FRONT, BACK, FRONT-LEFT, FRONT-RIGHT).
Assess the hand across the views, not the sheet layout. A near-white,
featureless view is an untextured side of the model, not pale burn tissue -
ignore it. Normal skin colour varies across people and lighting; do not call
ordinary skin tone, shadows, creases or jewellery a burn. You cannot
determine burn depth from an image, so prefer indeterminate when unsure.
Return ONLY a JSON object, no prose:

{"severity": "none|mild|moderate|severe",
 "burn_degree": "first|second|third|indeterminate",
 "confidence": 0.0,
 "findings": "one or two sentences, max 40 words",
 "notable_colours": ["red"]}

severity is your visual impression of how extensive and intense the burn looks.
burn_degree is an impression of depth:
- first: superficial - red, dry, no blisters
- second: partial thickness - blisters, wet, pink or white
- third: full thickness - white, charred, leathery
- indeterminate: the photo does not support a guess
Black, brown-black or dry grey-white leathery areas that replace normal skin
texture indicate third-degree, even with a red rim. Pale spots inside a black
area are eschar, not blisters.
A flat red patch without raised, pale, fluid-filled domes is first-degree at
most: use second-degree only when blisters are clearly visible as raised
bumps, never from redness or surface speckle alone.
Evidence rules (important):
- A burn is a distinct patch whose colour differs clearly from surrounding
  skin of the same hand. Ordinary skin tone, shadows between fingers,
  creases, nails, jewellery and texture seams are NOT burns.
- Report only colours you can actually see. Do not infer charred or white
  tissue from dark red alone; third-degree needs clearly blackened/charred
  or white leathery tissue.
- A photograph alone cannot reliably determine burn depth, so prefer
  indeterminate when unsure.
- Keep confidence at or below 0.7, and at or below 0.5 when the impression
  rests only on colour. Do not give treatment advice."""


def _is_local_endpoint(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def provider_status(config: Settings | None = None) -> dict:
    """Whether an AI vision endpoint is configured and usable here."""
    config = config or settings
    hosted = bool(os.environ.get("VERCEL"))
    local_endpoint = _is_local_endpoint(config.ai_vision_base_url)
    unreachable = hosted and local_endpoint
    configured = bool(config.ai_vision_model) and not unreachable
    note = None
    if unreachable:
        note = (
            "AI_VISION_BASE_URL points at localhost, which this deployment "
            "cannot reach; set it to a publicly reachable endpoint."
        )
    elif not configured:
        note = (
            "Set AI_VISION_MODEL (and AI_VISION_BASE_URL if not the local "
            "Ollama default) to enable AI mode."
        )
    return {
        "configured": configured,
        "mode": "ai",
        "provider": "openai-compatible",
        "model": config.ai_vision_model,
        "base_url": config.ai_vision_base_url,
        "endpoint_reachable_from_deployment": not unreachable,
        "basis": BASIS,
        "note": note,
    }


def _clean_json(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        parts = stripped.split("```")
        if len(parts) >= 2:
            stripped = parts[1]
        if stripped.lstrip().startswith("json"):
            stripped = stripped.lstrip()[4:]
    start, end = stripped.find("{"), stripped.rfind("}")
    if start >= 0 and end > start:
        stripped = stripped[start : end + 1]
    return stripped.strip()


def parse_ai_response(text: str) -> dict:
    """Validate the model's JSON reply and normalise its fields."""
    parsed = json.loads(_clean_json(text))
    if not isinstance(parsed, dict):
        raise ValueError("AI reply is not a JSON object")
    severity = str(parsed.get("severity", "")).strip().lower()
    if severity not in SEVERITIES:
        raise ValueError(f"AI reply has an invalid severity: {severity!r}")
    degree = str(parsed.get("burn_degree", "")).strip().lower()
    if degree not in BURN_DEGREES:
        degree = "indeterminate"
    try:
        confidence = float(parsed.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = min(1.0, max(0.0, confidence))
    # A 4B vision model is not calibrated enough to justify near-certainty;
    # cap reported confidence so downstream readers do not over-trust it.
    confidence = min(confidence, 0.8)
    findings = str(parsed.get("findings", "")).strip()[:400]
    raw_colours = parsed.get("notable_colours")
    colours = (
        [str(item)[:20] for item in raw_colours if isinstance(item, (str, int, float))][:6]
        if isinstance(raw_colours, list)
        else []
    )
    # Consistency guardrails: the degree must be supported by the model's own
    # reported evidence, and "no burn" can never carry a degree.
    evidence = f"{findings} {' '.join(colours)}".lower()
    if severity == "none":
        degree = "indeterminate"
    elif degree == "third" and not any(
        token in evidence for token in ("char", "black", "eschar", "leathery")
    ):
        degree = "second" if severity in {"moderate", "severe"} else "indeterminate"
    elif degree == "second" and not any(
        token in evidence
        for token in ("blister", "pale", "white", "pink", "wet", "broken")
    ):
        degree = "indeterminate"
    return {
        "severity": severity,
        "burn_degree": degree,
        "confidence": round(confidence, 2),
        "findings": findings,
        "notable_colours": colours,
    }


def compare_with_manual(ai_severity: str, manual_severity: str | None) -> str:
    """Position the AI band relative to the manual one."""
    if manual_severity not in SEVERITIES:
        return "no-manual-result"
    ai_rank, manual_rank = SEVERITIES.index(ai_severity), SEVERITIES.index(manual_severity)
    if ai_rank == manual_rank:
        return "agrees"
    return "higher" if ai_rank > manual_rank else "lower"


def _client(config: Settings) -> Any:
    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - depends on optional dependency
        raise RuntimeError("the openai SDK is required for AI mode") from exc
    if not config.ai_vision_model:
        raise RuntimeError(
            "AI mode is not configured: set AI_VISION_MODEL (and "
            "AI_VISION_BASE_URL if not the local Ollama default)"
        )
    return OpenAI(
        base_url=config.ai_vision_base_url,
        api_key=config.ai_vision_api_key or "local",
        timeout=config.ai_vision_timeout_seconds,
    )


def _unload_local_model(config: Settings) -> None:
    """Best-effort: ask a local Ollama server to unload the model now.

    Only for localhost endpoints - a hosted provider manages its own memory.
    """
    parsed = urlparse(config.ai_vision_base_url)
    if (parsed.hostname or "").lower() not in {"localhost", "127.0.0.1", "::1"}:
        return
    if not config.ai_vision_model:
        return
    try:
        import httpx

        httpx.post(
            f"{parsed.scheme or 'http'}://{parsed.netloc}/api/generate",
            json={"model": config.ai_vision_model, "keep_alive": 0},
            timeout=5.0,
        )
    except Exception:  # noqa: BLE001 - best effort only
        pass


def analyse_burn(
    image_bytes: bytes,
    mime_type: str,
    manual: dict,
    config: Settings | None = None,
) -> dict:
    """Ask the configured VLM for a second opinion and compare it to manual."""
    config = config or settings
    client = _client(config)
    manual_summary = json.dumps(
        {
            "manual_severity": manual.get("severity"),
            "flagged_fraction_of_hand": manual.get("roi_ratio"),
            "skin_rgb": manual.get("skin_rgb"),
            "flagged_rgb": manual.get("flagged_rgb"),
            "redness_delta": manual.get("redness_delta"),
        },
        default=str,
    )
    data_url = (
        f"data:{mime_type};base64,{base64.b64encode(image_bytes).decode('ascii')}"
    )
    completion = client.chat.completions.create(
        model=config.ai_vision_model or "",
        temperature=0,
        max_tokens=400,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "Manual colour analysis (for comparison only): "
                            f"{manual_summary}. Assess the photograph."
                        ),
                    },
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ],
    )
    try:
        text = completion.choices[0].message.content or ""
        parsed = parse_ai_response(text)
        return {
            "mode": "ai",
            "provider": "openai-compatible",
            "model": config.ai_vision_model,
            "agreement": compare_with_manual(
                parsed["severity"], manual.get("severity")
            ),
            "manual_severity": manual.get("severity"),
            "basis": BASIS,
            **parsed,
        }
    finally:
        # Give the RAM back on a local model server instead of holding it for
        # the server's keep-alive window.
        _unload_local_model(config)
