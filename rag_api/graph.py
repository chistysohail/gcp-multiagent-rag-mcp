"""LangGraph multi-agent workflow orchestrating RAG retrieval, private MCP tools, and synthesis."""

from __future__ import annotations

import logging
import re
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from opentelemetry import trace

from rag_api.embeddings import EmbeddingClient
from rag_api.llm import GeminiSynthesizer
from rag_api.mcp_client import MCPClient, MCPClientError
from rag_api.vectorstore import VectorStore

logger = logging.getLogger("scada.rag_api.graph")
tracer = trace.get_tracer("scada.rag_api.graph")

_RTU_ID_RE = re.compile(r"\b(RTU-[A-Z0-9]+(?:-[A-Z0-9]+)*)\b", re.IGNORECASE)
_SAMPLING_RATE_RE = re.compile(
    r"(?:sampl(?:ing|e)\s*(?:rate|freq(?:uency)?)?|fs)\s*(?:of|is|=|at|:)?\s*(\d+(?:\.\d+)?)\s*(?:hz|hertz)?",
    re.IGNORECASE,
)
_SIGNAL_FREQ_RE = re.compile(
    r"(?:signal\s*freq(?:uency)?|vibration\s*freq(?:uency)?|tone|blade[- ]pass|harmonic|f_?sig)"
    r"\s*(?:of|is|=|at|:)?\s*(\d+(?:\.\d+)?)\s*(?:hz|hertz)?",
    re.IGNORECASE,
)


class EngineeringAgentState(TypedDict, total=False):
    question: str
    rtu_id: str | None
    sampling_rate_hz: float | None
    signal_freq_hz: float | None
    needs_mcp: bool
    route: list[str]
    citations: list[dict[str, Any]]
    mcp_tool_calls: list[dict[str, Any]]
    telemetry: dict[str, Any] | None
    dsp_analysis: dict[str, Any] | None
    mcp_errors: list[str]
    answer: str
    model_used: str


def build_engineering_graph(
    vector_store: VectorStore,
    embedding_client: EmbeddingClient,
    mcp_client: MCPClient,
    synthesizer: GeminiSynthesizer,
    top_k: int = 4,
):
    """Build and compile the LangGraph StateGraph for SCADA & DSP engineering assistance."""

    async def router_node(state: EngineeringAgentState) -> EngineeringAgentState:
        with tracer.start_as_current_span("agent.router") as span:
            question = state["question"]
            rtu_id = state.get("rtu_id")
            if not rtu_id:
                match = _RTU_ID_RE.search(question)
                if match:
                    rtu_id = match.group(1).upper()

            fs = state.get("sampling_rate_hz")
            if fs is None:
                fs_match = _SAMPLING_RATE_RE.search(question)
                if fs_match:
                    fs = float(fs_match.group(1))

            f_sig = state.get("signal_freq_hz")
            if f_sig is None:
                sig_match = _SIGNAL_FREQ_RE.search(question)
                if sig_match:
                    f_sig = float(sig_match.group(1))

            needs_mcp = bool(rtu_id or (fs is not None and f_sig is not None))
            span.set_attribute("agent.rtu_id", rtu_id or "")
            span.set_attribute("agent.needs_mcp", needs_mcp)

            return {
                "rtu_id": rtu_id,
                "sampling_rate_hz": fs,
                "signal_freq_hz": f_sig,
                "needs_mcp": needs_mcp,
                "route": ["router_agent"],
                "mcp_tool_calls": [],
                "mcp_errors": [],
            }

    async def rag_retriever_node(state: EngineeringAgentState) -> EngineeringAgentState:
        with tracer.start_as_current_span("agent.rag_retriever") as span:
            query_embedding = embedding_client.embed_query(state["question"])
            retrieved = vector_store.search(query_embedding, top_k=top_k)
            citations = [
                {
                    "chunk_id": r.chunk_id,
                    "source_file": r.source_file,
                    "doc_title": r.doc_title,
                    "section_title": r.section_title,
                    "score": r.score,
                    "excerpt": r.content,
                }
                for r in retrieved
            ]
            span.set_attribute("rag.chunks_retrieved", len(citations))
            route = [*state.get("route", []), "rag_retriever_agent"]
            return {"citations": citations, "route": route}

    async def mcp_tool_node(state: EngineeringAgentState) -> EngineeringAgentState:
        with tracer.start_as_current_span("agent.mcp_tool_agent") as span:
            tool_calls = list(state.get("mcp_tool_calls", []))
            errors = list(state.get("mcp_errors", []))
            telemetry: dict[str, Any] | None = None
            dsp_analysis: dict[str, Any] | None = None

            rtu_id = state.get("rtu_id")
            fs = state.get("sampling_rate_hz")
            f_sig = state.get("signal_freq_hz")

            if rtu_id:
                try:
                    telemetry = await mcp_client.get_rtu_telemetry(rtu_id)
                    tool_calls.append(
                        {
                            "tool": "get_rtu_telemetry",
                            "arguments": {"rtu_id": rtu_id},
                            "status": "ok",
                        }
                    )
                    # Automatically chain telemetry sampling rate & dominant frequency into DSP tool
                    if fs is None and telemetry.get("sampling_rate_hz") is not None:
                        fs = float(telemetry["sampling_rate_hz"])
                    if f_sig is None and telemetry.get("dominant_signal_freq_hz") is not None:
                        f_sig = float(telemetry["dominant_signal_freq_hz"])
                except (MCPClientError, Exception) as exc:
                    logger.error("MCP get_rtu_telemetry failed: %s", exc)
                    errors.append(f"get_rtu_telemetry failed: {exc}")
                    tool_calls.append(
                        {
                            "tool": "get_rtu_telemetry",
                            "arguments": {"rtu_id": rtu_id},
                            "status": "error",
                            "error": str(exc),
                        }
                    )

            if fs is not None and f_sig is not None:
                try:
                    dsp_analysis = await mcp_client.analyze_signal(
                        sampling_rate_hz=fs, signal_freq_hz=f_sig
                    )
                    tool_calls.append(
                        {
                            "tool": "analyze_signal",
                            "arguments": {
                                "sampling_rate_hz": fs,
                                "signal_freq_hz": f_sig,
                            },
                            "status": "ok",
                        }
                    )
                except (MCPClientError, Exception) as exc:
                    logger.error("MCP analyze_signal failed: %s", exc)
                    errors.append(f"analyze_signal failed: {exc}")
                    tool_calls.append(
                        {
                            "tool": "analyze_signal",
                            "arguments": {"sampling_rate_hz": fs, "signal_freq_hz": f_sig},
                            "status": "error",
                            "error": str(exc),
                        }
                    )

            span.set_attribute("mcp.tool_call_count", len(tool_calls))
            route = [*state.get("route", []), "mcp_tool_agent"]
            return {
                "telemetry": telemetry,
                "dsp_analysis": dsp_analysis,
                "mcp_tool_calls": tool_calls,
                "mcp_errors": errors,
                "sampling_rate_hz": fs,
                "signal_freq_hz": f_sig,
                "route": route,
            }

    async def synthesizer_node(state: EngineeringAgentState) -> EngineeringAgentState:
        with tracer.start_as_current_span("agent.synthesizer") as span:
            answer, model_used = synthesizer.synthesize(
                question=state["question"],
                citations=state.get("citations", []),
                telemetry=state.get("telemetry"),
                dsp_analysis=state.get("dsp_analysis"),
            )
            span.set_attribute("llm.model_used", model_used)
            route = [*state.get("route", []), "synthesizer_agent"]
            return {"answer": answer, "model_used": model_used, "route": route}

    def should_call_mcp(state: EngineeringAgentState) -> str:
        return "mcp_tool_agent" if state.get("needs_mcp") else "synthesizer_agent"

    graph = StateGraph(EngineeringAgentState)
    graph.add_node("router_agent", router_node)
    graph.add_node("rag_retriever_agent", rag_retriever_node)
    graph.add_node("mcp_tool_agent", mcp_tool_node)
    graph.add_node("synthesizer_agent", synthesizer_node)

    graph.add_edge(START, "router_agent")
    graph.add_edge("router_agent", "rag_retriever_agent")
    graph.add_conditional_edges(
        "rag_retriever_agent",
        should_call_mcp,
        {
            "mcp_tool_agent": "mcp_tool_agent",
            "synthesizer_agent": "synthesizer_agent",
        },
    )
    graph.add_edge("mcp_tool_agent", "synthesizer_agent")
    graph.add_edge("synthesizer_agent", END)

    return graph.compile()
