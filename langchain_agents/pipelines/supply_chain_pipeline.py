"""
End-to-end Supply Chain Pipeline with LangSmith tracing.

SupplyChainPipeline is the single public entry point for the LangGraph
agent system. It:

1. Compiles the StateGraph (optionally with a checkpointer for persistence).
2. Wraps every run with a LangSmith trace via @traceable.
3. Pre-processes raw API requests into SupplyChainState.
4. Runs the LCEL analysis chain to classify the task before handing off
   to the graph for multi-agent execution.
5. Returns a structured PipelineResult.

Environment variables required
-------------------------------
ANTHROPIC_API_KEY      Claude API key
LANGCHAIN_API_KEY      LangSmith API key
LANGCHAIN_TRACING_V2   "true"  (enables LangSmith tracing)
LANGCHAIN_PROJECT      Project name shown in LangSmith UI
                       (default: "supply-chain-ai")
"""

from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import structlog
from langsmith import traceable
from langsmith.run_helpers import get_current_run_tree

from langchain_agents.chains.analysis_chain import build_analysis_chain
from langchain_agents.chains.report_chain import build_summary_chain
from langchain_agents.graphs.supply_chain_graph import compile_graph
from langchain_agents.state import SupplyChainState

logger = structlog.get_logger()

# Ensure LangSmith tracing is enabled when env var is set
_LANGSMITH_PROJECT = os.getenv("LANGCHAIN_PROJECT", "supply-chain-ai")


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------
@dataclass
class PipelineResult:
    task_id: str
    task_type: str
    priority: str
    status: str                          # "completed" | "error"
    final_report: Optional[str]
    aggregated_summary: Optional[str]
    action_items: List[str]
    alerts: List[Dict[str, Any]]
    agent_results: List[Dict[str, Any]]
    execution_time_ms: int
    langsmith_run_url: Optional[str] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "task_type": self.task_type,
            "priority": self.priority,
            "status": self.status,
            "final_report": self.final_report,
            "aggregated_summary": self.aggregated_summary,
            "action_items": self.action_items,
            "alerts": self.alerts,
            "agent_results": self.agent_results,
            "execution_time_ms": self.execution_time_ms,
            "langsmith_run_url": self.langsmith_run_url,
            "error": self.error,
            "metadata": self.metadata,
        }


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
class SupplyChainPipeline:
    """
    Orchestrates the full supply chain agent pipeline.

    Usage::

        pipeline = SupplyChainPipeline()

        result = pipeline.run({
            "task_type": "comprehensive_analysis",
            "priority": "high",
            "data": {
                "warehouse_id": "WH-001",
                "skus": ["SKU-1234", "SKU-5678"],
            },
        })

        print(result.final_report)
        print(result.langsmith_run_url)  # link to trace in LangSmith UI

    Async usage::

        result = await pipeline.arun({...})
    """

    def __init__(self, checkpointer=None):
        """
        Args:
            checkpointer: Optional LangGraph checkpointer for state persistence.
                          Use SqliteSaver("./checkpoints.db") for local dev,
                          or RedisSaver for production.
        """
        self._graph = compile_graph(checkpointer=checkpointer)
        self._analysis_chain = build_analysis_chain()
        self._summary_chain = build_summary_chain()

        logger.info(
            "SupplyChainPipeline initialised",
            langsmith_project=_LANGSMITH_PROJECT,
            tracing_enabled=os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true",
        )

    # ------------------------------------------------------------------
    # State builder
    # ------------------------------------------------------------------
    def _build_initial_state(self, request: Dict[str, Any]) -> SupplyChainState:
        task_id = request.get("task_id") or str(uuid.uuid4())
        task_type = request.get("task_type", "comprehensive_analysis")
        priority = request.get("priority", "medium")
        raw_input = request.get("data", {})

        return SupplyChainState(
            task_id=task_id,
            task_type=task_type,
            priority=priority,
            raw_input=raw_input,
            classification=None,
            next_nodes=[],
            agent_results=[],
            aggregated_summary=None,
            action_items=[],
            alerts=[],
            final_report=None,
            messages=[],
            iteration=0,
            error=None,
            langsmith_run_id=None,
        )

    # ------------------------------------------------------------------
    # Pre-classification (LCEL analysis chain)
    # ------------------------------------------------------------------
    def _classify_task(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run the LCEL analysis chain to classify the task before graph execution.
        Overrides task_type / priority in the request if LLM has higher confidence.
        """
        try:
            classification = self._analysis_chain.invoke({
                "task_description": request.get("task_description", request.get("task_type", "supply chain analysis")),
                "context": request.get("data", {}),
            })
            # Only override if confidence > 0.7
            if classification.confidence > 0.7:
                request = {
                    **request,
                    "task_type": classification.task_type,
                    "priority": classification.priority,
                }
            logger.info(
                "Task classified",
                task_type=classification.task_type,
                priority=classification.priority,
                confidence=classification.confidence,
            )
        except Exception as e:
            logger.warning("Classification chain failed, using request defaults", error=str(e))
        return request

    # ------------------------------------------------------------------
    # Sync run
    # ------------------------------------------------------------------
    @traceable(name="supply_chain_pipeline", project_name=_LANGSMITH_PROJECT)
    def run(self, request: Dict[str, Any]) -> PipelineResult:
        """
        Execute the full supply chain pipeline synchronously.

        Args:
            request: Dict with keys:
                - task_type        : str (optional, auto-classified if omitted)
                - task_description : str (used for LLM classification)
                - priority         : str (default "medium")
                - data             : dict (domain-specific context)

        Returns:
            PipelineResult with report, action items, and LangSmith trace URL.
        """
        start = time.time()
        task_id = request.get("task_id") or str(uuid.uuid4())

        logger.info("Pipeline run started", task_id=task_id)

        try:
            # 1. LCEL pre-classification
            request = {**request, "task_id": task_id}
            request = self._classify_task(request)

            # 2. Build initial graph state
            initial_state = self._build_initial_state(request)

            # 3. Run LangGraph
            config = {"configurable": {"thread_id": task_id}}
            final_state: SupplyChainState = self._graph.invoke(initial_state, config=config)

            # 4. Extract LangSmith run URL if available
            langsmith_url = None
            try:
                run_tree = get_current_run_tree()
                if run_tree:
                    langsmith_url = f"https://smith.langchain.com/public/{run_tree.id}/r"
            except Exception:
                pass

            elapsed_ms = int((time.time() - start) * 1000)
            logger.info("Pipeline run completed", task_id=task_id, elapsed_ms=elapsed_ms)

            return PipelineResult(
                task_id=task_id,
                task_type=final_state.get("task_type", request.get("task_type", "unknown")),
                priority=final_state.get("priority", request.get("priority", "medium")),
                status="completed",
                final_report=final_state.get("final_report"),
                aggregated_summary=final_state.get("aggregated_summary"),
                action_items=final_state.get("action_items", []),
                alerts=final_state.get("alerts", []),
                agent_results=final_state.get("agent_results", []),
                execution_time_ms=elapsed_ms,
                langsmith_run_url=langsmith_url,
                metadata={
                    "agents_run": [r["agent"] for r in final_state.get("agent_results", [])],
                    "langsmith_project": _LANGSMITH_PROJECT,
                },
            )

        except Exception as e:
            elapsed_ms = int((time.time() - start) * 1000)
            logger.error("Pipeline run failed", task_id=task_id, error=str(e))
            return PipelineResult(
                task_id=task_id,
                task_type=request.get("task_type", "unknown"),
                priority=request.get("priority", "medium"),
                status="error",
                final_report=None,
                aggregated_summary=None,
                action_items=[],
                alerts=[],
                agent_results=[],
                execution_time_ms=elapsed_ms,
                error=str(e),
            )

    # ------------------------------------------------------------------
    # Async run
    # ------------------------------------------------------------------
    @traceable(name="supply_chain_pipeline_async", project_name=_LANGSMITH_PROJECT)
    async def arun(self, request: Dict[str, Any]) -> PipelineResult:
        """
        Async version of run() — uses graph.ainvoke() for non-blocking execution.
        """
        import asyncio

        start = time.time()
        task_id = request.get("task_id") or str(uuid.uuid4())

        logger.info("Async pipeline run started", task_id=task_id)

        try:
            request = {**request, "task_id": task_id}
            # Run classification in executor to avoid blocking
            loop = asyncio.get_event_loop()
            request = await loop.run_in_executor(None, self._classify_task, request)

            initial_state = self._build_initial_state(request)
            config = {"configurable": {"thread_id": task_id}}
            final_state: SupplyChainState = await self._graph.ainvoke(initial_state, config=config)

            elapsed_ms = int((time.time() - start) * 1000)
            logger.info("Async pipeline completed", task_id=task_id, elapsed_ms=elapsed_ms)

            return PipelineResult(
                task_id=task_id,
                task_type=final_state.get("task_type", request.get("task_type", "unknown")),
                priority=final_state.get("priority", request.get("priority", "medium")),
                status="completed",
                final_report=final_state.get("final_report"),
                aggregated_summary=final_state.get("aggregated_summary"),
                action_items=final_state.get("action_items", []),
                alerts=final_state.get("alerts", []),
                agent_results=final_state.get("agent_results", []),
                execution_time_ms=elapsed_ms,
                metadata={"agents_run": [r["agent"] for r in final_state.get("agent_results", [])]},
            )

        except Exception as e:
            elapsed_ms = int((time.time() - start) * 1000)
            logger.error("Async pipeline failed", task_id=task_id, error=str(e))
            return PipelineResult(
                task_id=task_id,
                task_type=request.get("task_type", "unknown"),
                priority=request.get("priority", "medium"),
                status="error",
                final_report=None,
                aggregated_summary=None,
                action_items=[],
                alerts=[],
                agent_results=[],
                execution_time_ms=elapsed_ms,
                error=str(e),
            )

    # ------------------------------------------------------------------
    # Streaming run
    # ------------------------------------------------------------------
    def stream(self, request: Dict[str, Any]):
        """
        Stream graph execution — yields state updates from each node as they complete.

        Usage::

            pipeline = SupplyChainPipeline()
            for event in pipeline.stream({"task_type": "inventory_check", "data": {}}):
                node_name, state_update = event
                print(f"Node {node_name} completed")
        """
        task_id = request.get("task_id") or str(uuid.uuid4())
        request = {**request, "task_id": task_id}
        request = self._classify_task(request)
        initial_state = self._build_initial_state(request)
        config = {"configurable": {"thread_id": task_id}}

        for event in self._graph.stream(initial_state, config=config, stream_mode="updates"):
            yield event
