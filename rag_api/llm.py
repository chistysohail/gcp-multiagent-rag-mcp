"""Vertex AI Gemini synthesis client with deterministic engineering fallback."""

from __future__ import annotations

import json
import logging
from typing import Any

from rag_api.config import Settings

logger = logging.getLogger("scada.rag_api.llm")

SYSTEM_PROMPT = """You are a Principal Industrial SCADA & Digital Signal Processing (DSP) Engineer.
Your job is to synthesize authoritative, concise, and mathematically accurate engineering guidance
using:
1. Retrieved SCADA/DSP docs (cite filenames in brackets, e.g. [02_nyquist_shannon.md]).
2. Live PLC/RTU telemetry returned by the private MCP tool `get_rtu_telemetry` (when present).
3. Quantitative Nyquist/aliasing DSP analysis returned by `analyze_signal` (when present).

Rules:
- Never fabricate RTU measurements or frequencies not provided in the context.
- Clearly state Nyquist limit, aliasing status, folded frequency (if aliased), and next steps.
- Keep responses structured with: Diagnosis, Quantitative Analysis, and Recommended Actions.
"""


class GeminiSynthesizer:
    """Synthesizes multi-agent RAG + MCP findings via Vertex AI Gemini or offline mode."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.backend_used = "offline"
        self._genai_client = None

        if settings.llm_backend.lower() == "vertex":
            try:
                from google import genai

                self._genai_client = genai.Client(
                    vertexai=True,
                    project=settings.gcp_project_id,
                    location=settings.gcp_region,
                )
                self.backend_used = f"vertex:{settings.vertex_model}"
            except Exception as exc:  # pragma: no cover - graceful degradation
                logger.warning("Vertex AI Gemini init failed, falling back to offline: %s", exc)
                self._genai_client = None

    def synthesize(
        self,
        question: str,
        citations: list[dict[str, Any]],
        telemetry: dict[str, Any] | None,
        dsp_analysis: dict[str, Any] | None,
    ) -> tuple[str, str]:
        """Return (answer_text, model_backend_used)."""
        if self._genai_client is not None:
            prompt = self._build_prompt(question, citations, telemetry, dsp_analysis)
            try:
                from google.genai import types

                response = self._genai_client.models.generate_content(
                    model=self.settings.vertex_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=0.2,
                        max_output_tokens=1024,
                    ),
                )
                if response.text:
                    return response.text.strip(), f"vertex:{self.settings.vertex_model}"
            except Exception as exc:  # pragma: no cover - graceful degradation
                logger.warning("Vertex AI generate_content failed (%s); using fallback.", exc)

        return (
            self._offline_synthesize(question, citations, telemetry, dsp_analysis),
            "offline-deterministic",
        )

    @staticmethod
    def _build_prompt(
        question: str,
        citations: list[dict[str, Any]],
        telemetry: dict[str, Any] | None,
        dsp_analysis: dict[str, Any] | None,
    ) -> str:
        kb_blocks = [
            f"[{c['source_file']} | {c['section_title']} (score={c['score']})]\n{c['excerpt']}"
            for c in citations
        ]
        parts = [
            f"### Engineering Query\n{question}",
            "### Retrieved SCADA/DSP Reference Context\n" + ("\n\n".join(kb_blocks) or "None"),
        ]
        if telemetry is not None:
            parts.append(f"### Live RTU Telemetry (MCP)\n{json.dumps(telemetry, indent=2)}")
        if dsp_analysis is not None:
            parts.append(f"### Signal DSP Analysis (MCP)\n{json.dumps(dsp_analysis, indent=2)}")
        return "\n\n".join(parts)

    @staticmethod
    def _offline_synthesize(
        question: str,
        citations: list[dict[str, Any]],
        telemetry: dict[str, Any] | None,
        dsp_analysis: dict[str, Any] | None,
    ) -> str:
        lines: list[str] = ["## Engineering Assessment"]

        if telemetry:
            alarms = telemetry.get("active_alarms", [])
            alarm_codes = ", ".join(a["code"] for a in alarms) if alarms else "None"
            lines.append(
                f"- **Asset Telemetry ({telemetry['rtu_id']})**: {telemetry['asset_type']} at "
                f"{telemetry['site']}. Status: `{telemetry['status']}`, "
                f"Sampling Rate: `{telemetry['sampling_rate_hz']} Hz`, "
                f"Dominant Frequency: `{telemetry['dominant_signal_freq_hz']} Hz`, "
                f"SNR: `{telemetry.get('snr_db')} dB`, Active Alarms: `{alarm_codes}`."
            )

        if dsp_analysis:
            lines.append(
                f"- **DSP Nyquist Analysis (`{dsp_analysis['severity']}`)**: "
                f"{dsp_analysis['engineering_summary']}"
            )
            min_fs = dsp_analysis["recommended_min_sampling_rate_hz"]
            lines.append(
                f"- **Key Metrics**: Nyquist Limit = `{dsp_analysis['nyquist_limit_hz']} Hz`, "
                f"Aliased = `{dsp_analysis['is_aliased']}`, "
                f"Apparent Frequency = `{dsp_analysis['apparent_freq_hz']} Hz`, "
                f"Recommended Min Sampling Rate = `{min_fs} Hz`."
            )
            lines.append("\n### Recommended Actions")
            for rec in dsp_analysis.get("recommendations", []):
                lines.append(f"- {rec}")

        if citations:
            lines.append("\n### Referenced SCADA & DSP Documentation")
            for c in citations[:3]:
                snippet = c["excerpt"].replace("\n", " ")[:240].strip()
                lines.append(f"- **[{c['source_file']}] ({c['section_title']})**: {snippet}...")

        if not telemetry and not dsp_analysis and not citations:
            lines.append(f"No telemetry or documentation matched query: {question}")

        return "\n".join(lines)
