"""
LangGraph node functions for the supply chain pipeline.

Each node receives the full SupplyChainState, does focused work, and
returns a partial dict that is merged back into the state.

Node map
--------
triage_node           → classifies the task and sets next_nodes
inventory_node        → runs inventory analysis via Claude + tools
order_node            → runs order processing analysis
supplier_node         → evaluates supplier health
logistics_node        → reviews shipments and routing
forecast_node         → runs demand forecasting
anomaly_node          → runs anomaly detection
aggregator_node       → merges all AgentResult entries into a summary
report_node           → generates the final LCEL-powered markdown report
notification_node     → dispatches Slack alerts for critical findings
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Dict, List

import structlog
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate

from langchain_agents.state import AgentResult, SupplyChainState
from langchain_agents.tools import (
    FORECAST_TOOLS,
    INVENTORY_TOOLS,
    LOGISTICS_TOOLS,
    ORDER_TOOLS,
    SUPPLIER_TOOLS,
)

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Shared LLM — Claude via langchain-anthropic
# ---------------------------------------------------------------------------
def _get_llm(temperature: float = 0.0) -> ChatAnthropic:
    """Return a ChatAnthropic instance bound to Claude Opus 4."""
    return ChatAnthropic(
        model="claude-opus-4-6",
        temperature=temperature,
        max_tokens=4096,
    )


def _run_agent_with_tools(
    system_prompt: str,
    user_prompt: str,
    tools: list,
    agent_name: str,
) -> AgentResult:
    """
    Run a ReAct-style agent loop using ChatAnthropic.bind_tools().
    Returns a structured AgentResult dict.
    """
    start = time.time()
    llm = _get_llm()
    llm_with_tools = llm.bind_tools(tools)

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]

    # Agentic loop — max 8 tool-call rounds
    for _ in range(8):
        response = llm_with_tools.invoke(messages)
        messages.append(response)

        tool_calls = getattr(response, "tool_calls", [])
        if not tool_calls:
            break  # end_turn — no more tool calls

        # Execute each tool call
        for tc in tool_calls:
            tool_map = {t.name: t for t in tools}
            tool_fn = tool_map.get(tc["name"])
            if tool_fn:
                tool_result = tool_fn.invoke(tc["args"])
                from langchain_core.messages import ToolMessage
                messages.append(
                    ToolMessage(content=str(tool_result), tool_call_id=tc["id"])
                )

    final_text = response.content if isinstance(response.content, str) else str(response.content)
    elapsed_ms = int((time.time() - start) * 1000)

    return AgentResult(
        agent=agent_name,
        status="success",
        output={"analysis": final_text},
        latency_ms=elapsed_ms,
        error=None,
    )


# ---------------------------------------------------------------------------
# Node: triage
# ---------------------------------------------------------------------------
TASK_TYPE_TO_NODES: Dict[str, List[str]] = {
    "inventory_check":          ["inventory_node"],
    "order_processing":         ["order_node", "inventory_node"],
    "supplier_evaluation":      ["supplier_node"],
    "logistics_optimization":   ["logistics_node"],
    "demand_forecasting":       ["forecast_node"],
    "anomaly_detection":        ["anomaly_node"],
    "comprehensive_analysis":   [
        "inventory_node", "order_node", "supplier_node",
        "logistics_node", "forecast_node", "anomaly_node",
    ],
}


def triage_node(state: SupplyChainState) -> Dict[str, Any]:
    """Classify the incoming task and determine which nodes to run."""
    task_type = state.get("task_type", "comprehensive_analysis")
    priority = state.get("priority", "medium")

    next_nodes = TASK_TYPE_TO_NODES.get(task_type, TASK_TYPE_TO_NODES["comprehensive_analysis"])

    classification = {
        "task_type": task_type,
        "priority": priority,
        "agents_needed": next_nodes,
        "execution_strategy": "parallel" if len(next_nodes) > 1 else "sequential",
        "reasoning": f"Task type '{task_type}' maps to nodes: {next_nodes}",
    }

    logger.info("Triage complete", task_id=state["task_id"], next_nodes=next_nodes)
    return {"classification": classification, "next_nodes": next_nodes, "iteration": 1}


# ---------------------------------------------------------------------------
# Node: inventory
# ---------------------------------------------------------------------------
def inventory_node(state: SupplyChainState) -> Dict[str, Any]:
    """Analyze inventory health using Claude + inventory tools."""
    raw = state.get("raw_input", {})
    result = _run_agent_with_tools(
        system_prompt=(
            "You are an expert inventory management analyst. "
            "Use the available tools to assess inventory health, identify low-stock items, "
            "and produce reorder recommendations. Be concise and data-driven."
        ),
        user_prompt=(
            f"Analyze the inventory situation for the following context:\n"
            f"{json.dumps(raw, default=str, indent=2)}\n\n"
            "1. Check overall stock levels.\n"
            "2. Identify items below reorder point.\n"
            "3. Calculate turnover for flagged SKUs.\n"
            "4. Recommend reorder actions with quantities and priority."
        ),
        tools=INVENTORY_TOOLS,
        agent_name="inventory_node",
    )
    return {"agent_results": [result]}


# ---------------------------------------------------------------------------
# Node: order
# ---------------------------------------------------------------------------
def order_node(state: SupplyChainState) -> Dict[str, Any]:
    """Process and analyze order backlog using Claude + order tools."""
    raw = state.get("raw_input", {})
    result = _run_agent_with_tools(
        system_prompt=(
            "You are an order management specialist. "
            "Use the tools to review pending orders, calculate fulfillment KPIs, "
            "and suggest actions to clear backlog or resolve exceptions."
        ),
        user_prompt=(
            f"Review the order pipeline for:\n{json.dumps(raw, default=str, indent=2)}\n\n"
            "1. List pending / processing orders.\n"
            "2. Compute current fulfillment rate.\n"
            "3. Identify high-priority orders needing immediate action.\n"
            "4. Propose processing actions."
        ),
        tools=ORDER_TOOLS,
        agent_name="order_node",
    )
    return {"agent_results": [result]}


# ---------------------------------------------------------------------------
# Node: supplier
# ---------------------------------------------------------------------------
def supplier_node(state: SupplyChainState) -> Dict[str, Any]:
    """Evaluate supplier performance using Claude + supplier tools."""
    raw = state.get("raw_input", {})
    result = _run_agent_with_tools(
        system_prompt=(
            "You are a supplier performance analyst. "
            "Use the available tools to score suppliers, identify risks, "
            "and recommend sourcing strategy changes."
        ),
        user_prompt=(
            f"Evaluate supplier health for:\n{json.dumps(raw, default=str, indent=2)}\n\n"
            "1. Retrieve scorecards for key suppliers.\n"
            "2. Identify suppliers below performance threshold.\n"
            "3. Flag any active risks.\n"
            "4. Recommend backup sourcing options."
        ),
        tools=SUPPLIER_TOOLS,
        agent_name="supplier_node",
    )
    return {"agent_results": [result]}


# ---------------------------------------------------------------------------
# Node: logistics
# ---------------------------------------------------------------------------
def logistics_node(state: SupplyChainState) -> Dict[str, Any]:
    """Optimize logistics and surface delayed shipments."""
    raw = state.get("raw_input", {})
    result = _run_agent_with_tools(
        system_prompt=(
            "You are a logistics optimization specialist. "
            "Use the tools to identify delayed shipments, optimize routes, "
            "and reduce freight costs."
        ),
        user_prompt=(
            f"Assess logistics for:\n{json.dumps(raw, default=str, indent=2)}\n\n"
            "1. Identify delayed shipments.\n"
            "2. Suggest route optimizations for upcoming freight.\n"
            "3. Estimate cost savings from carrier switching.\n"
            "4. Escalate customer-impacting delays."
        ),
        tools=LOGISTICS_TOOLS,
        agent_name="logistics_node",
    )
    return {"agent_results": [result]}


# ---------------------------------------------------------------------------
# Node: forecast
# ---------------------------------------------------------------------------
def forecast_node(state: SupplyChainState) -> Dict[str, Any]:
    """Run demand forecasting and seasonal analysis."""
    raw = state.get("raw_input", {})
    result = _run_agent_with_tools(
        system_prompt=(
            "You are a demand planning specialist. "
            "Use the MLflow forecasting tools to predict demand, identify seasonal patterns, "
            "and adjust safety stock recommendations."
        ),
        user_prompt=(
            f"Generate demand forecasts for:\n{json.dumps(raw, default=str, indent=2)}\n\n"
            "1. Forecast demand for key SKUs over the next 30 days.\n"
            "2. Check seasonal patterns.\n"
            "3. Flag model quality issues (MAPE > 15%).\n"
            "4. Recommend inventory adjustments based on forecasts."
        ),
        tools=FORECAST_TOOLS,
        agent_name="forecast_node",
    )
    return {"agent_results": [result]}


# ---------------------------------------------------------------------------
# Node: anomaly
# ---------------------------------------------------------------------------
def anomaly_node(state: SupplyChainState) -> Dict[str, Any]:
    """Detect anomalies across all supply chain domains."""
    raw = state.get("raw_input", {})
    result = _run_agent_with_tools(
        system_prompt=(
            "You are a supply chain anomaly detection analyst. "
            "Use the IsolationForest model to detect unusual patterns in orders, "
            "inventory, shipments, and supplier behaviour. "
            "Prioritise critical anomalies and recommend remediation."
        ),
        user_prompt=(
            f"Run anomaly detection for:\n{json.dumps(raw, default=str, indent=2)}\n\n"
            "1. Scan all domains for anomalies.\n"
            "2. Rank by severity.\n"
            "3. Check model performance metrics.\n"
            "4. Recommend immediate actions for critical findings."
        ),
        tools=FORECAST_TOOLS,   # includes detect_supply_chain_anomalies + model metrics
        agent_name="anomaly_node",
    )
    return {"agent_results": [result]}


# ---------------------------------------------------------------------------
# Node: aggregator
# ---------------------------------------------------------------------------
def aggregator_node(state: SupplyChainState) -> Dict[str, Any]:
    """Merge all agent results into a coherent summary."""
    results = state.get("agent_results", [])
    if not results:
        return {
            "aggregated_summary": "No agent results available.",
            "alerts": [],
            "action_items": [],
        }

    llm = _get_llm(temperature=0.1)
    results_text = "\n\n".join(
        f"### {r['agent'].replace('_node', '').title()} Agent\n{r['output'].get('analysis', '')}"
        for r in results
        if r["status"] == "success"
    )

    prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are a supply chain executive assistant. "
            "Synthesize the agent reports below into:\n"
            "1. A 3–5 sentence executive summary.\n"
            "2. Numbered action items (highest priority first).\n"
            "3. Any CRITICAL or HIGH severity alerts that require immediate attention.\n"
            "Be concise. Use markdown formatting."
        )),
        ("human", "Agent reports:\n\n{reports}"),
    ])

    chain = prompt | llm
    response = chain.invoke({"reports": results_text})
    summary_text = response.content if isinstance(response.content, str) else str(response.content)

    # Extract simple action items from the summary
    action_items = [
        line.strip().lstrip("0123456789.-) ")
        for line in summary_text.split("\n")
        if line.strip() and line.strip()[0].isdigit()
    ][:10]

    # Build alert list from anomaly/error results
    alerts = []
    for r in results:
        if r["status"] == "error":
            alerts.append({
                "type": "agent_error",
                "severity": "high",
                "message": f"{r['agent']} failed: {r.get('error')}",
            })

    return {
        "aggregated_summary": summary_text,
        "action_items": action_items,
        "alerts": alerts,
    }


# ---------------------------------------------------------------------------
# Node: notification
# ---------------------------------------------------------------------------
def notification_node(state: SupplyChainState) -> Dict[str, Any]:
    """Log critical alerts (production: post to Slack via app.core.slack_notifier)."""
    alerts = state.get("alerts", [])
    critical = [a for a in alerts if a.get("severity") in ("critical", "high")]
    if critical:
        logger.warning(
            "Supply chain alerts detected",
            task_id=state["task_id"],
            alert_count=len(critical),
            alerts=critical,
        )
    else:
        logger.info("No critical alerts", task_id=state["task_id"])
    return {}
