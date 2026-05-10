"""
Shared state definition for the LangGraph supply chain pipeline.

SupplyChainState is passed between every node in the StateGraph.
Fields are additive — nodes append to lists and update specific keys.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, Optional, Sequence
from typing_extensions import TypedDict

from langchain_core.messages import BaseMessage


# ---------------------------------------------------------------------------
# Message accumulator — nodes append messages; never overwrite
# ---------------------------------------------------------------------------
MessageList = Annotated[List[BaseMessage], operator.add]


class TaskClassification(TypedDict):
    task_type: str          # e.g. "inventory_check", "order_processing"
    priority: str           # "low" | "medium" | "high" | "critical"
    agents_needed: List[str]
    execution_strategy: str  # "sequential" | "parallel" | "conditional"
    reasoning: str


class AgentResult(TypedDict):
    agent: str
    status: str             # "success" | "error" | "skipped"
    output: Dict[str, Any]
    latency_ms: int
    error: Optional[str]


class SupplyChainState(TypedDict):
    # ---- input ----
    task_id: str
    task_type: str
    priority: str
    raw_input: Dict[str, Any]

    # ---- routing ----
    classification: Optional[TaskClassification]
    next_nodes: List[str]           # nodes to fan-out to after triage

    # ---- per-agent outputs (accumulated) ----
    agent_results: Annotated[List[AgentResult], operator.add]

    # ---- final outputs ----
    aggregated_summary: Optional[str]
    action_items: Annotated[List[str], operator.add]
    alerts: Annotated[List[Dict[str, Any]], operator.add]
    final_report: Optional[str]

    # ---- conversation messages for LangChain ----
    messages: MessageList

    # ---- metadata ----
    iteration: int
    error: Optional[str]
    langsmith_run_id: Optional[str]
