"""
LangGraph StateGraph for the Supply Chain AI Platform.

Graph topology
--------------

          ┌─────────────┐
          │  triage_node │  ← entry point
          └──────┬──────┘
                 │  conditional fan-out (send_to_nodes)
        ┌────────┼──────────────────────┐
        ▼        ▼        ▼             ▼
  inventory_  order_   supplier_  logistics_
    node       node      node       node
        \        |         /          |
         \       |        /           |
          ▼      ▼       ▼            ▼
        forecast_node   anomaly_node
              \              /
               ▼            ▼
            aggregator_node   ← joins all parallel branches
                   │
            report_node   (LCEL chain: final markdown report)
                   │
          notification_node
                   │
                  END

Parallel fan-out is implemented via Send() objects returned from
the router function, allowing nodes to run concurrently.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal

from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from langchain_agents.graphs.nodes import (
    aggregator_node,
    anomaly_node,
    forecast_node,
    inventory_node,
    logistics_node,
    notification_node,
    order_node,
    supplier_node,
    triage_node,
)
from langchain_agents.chains.report_chain import build_report_chain
from langchain_agents.state import SupplyChainState


# ---------------------------------------------------------------------------
# Report node — wraps the LCEL report chain
# ---------------------------------------------------------------------------
def report_node(state: SupplyChainState) -> Dict[str, Any]:
    """Generate the final markdown report using the LCEL report chain."""
    chain = build_report_chain()
    report = chain.invoke({
        "task_type": state.get("task_type", "unknown"),
        "priority": state.get("priority", "medium"),
        "summary": state.get("aggregated_summary", "No summary available."),
        "action_items": "\n".join(
            f"- {a}" for a in state.get("action_items", [])
        ) or "None identified.",
        "agent_count": len(state.get("agent_results", [])),
    })
    return {"final_report": report}


# ---------------------------------------------------------------------------
# Conditional router — determines which specialist nodes to fan-out to
# ---------------------------------------------------------------------------
def route_after_triage(state: SupplyChainState) -> List[str]:
    """
    Return the list of node names to execute in parallel after triage.
    LangGraph will send the state to all returned nodes simultaneously.
    """
    return state.get("next_nodes", ["inventory_node"])


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------
def build_graph() -> StateGraph:
    """Construct the supply chain StateGraph (not yet compiled)."""
    graph = StateGraph(SupplyChainState)

    # Register all nodes
    graph.add_node("triage_node", triage_node)
    graph.add_node("inventory_node", inventory_node)
    graph.add_node("order_node", order_node)
    graph.add_node("supplier_node", supplier_node)
    graph.add_node("logistics_node", logistics_node)
    graph.add_node("forecast_node", forecast_node)
    graph.add_node("anomaly_node", anomaly_node)
    graph.add_node("aggregator_node", aggregator_node)
    graph.add_node("report_node", report_node)
    graph.add_node("notification_node", notification_node)

    # Entry point
    graph.add_edge(START, "triage_node")

    # Conditional fan-out from triage to specialist nodes
    graph.add_conditional_edges(
        "triage_node",
        route_after_triage,
        {
            "inventory_node": "inventory_node",
            "order_node": "order_node",
            "supplier_node": "supplier_node",
            "logistics_node": "logistics_node",
            "forecast_node": "forecast_node",
            "anomaly_node": "anomaly_node",
        },
    )

    # All specialist nodes feed into aggregator
    for specialist in [
        "inventory_node", "order_node", "supplier_node",
        "logistics_node", "forecast_node", "anomaly_node",
    ]:
        graph.add_edge(specialist, "aggregator_node")

    # Linear tail: aggregator → report → notification → END
    graph.add_edge("aggregator_node", "report_node")
    graph.add_edge("report_node", "notification_node")
    graph.add_edge("notification_node", END)

    return graph


def compile_graph(checkpointer=None):
    """
    Compile the StateGraph into a runnable.

    Args:
        checkpointer: Optional LangGraph checkpointer for persistence
                      (e.g. SqliteSaver, RedisSaver for production).

    Returns:
        Compiled CompiledGraph ready for .invoke() / .stream().
    """
    graph = build_graph()
    kwargs: Dict[str, Any] = {}
    if checkpointer is not None:
        kwargs["checkpointer"] = checkpointer
    return graph.compile(**kwargs)
