"""
LCEL analysis chain — classifies and routes incoming supply chain tasks.

Chain signature
---------------
Input : {"task_description": str, "context": dict}
Output: TaskClassification dict (task_type, priority, agents_needed, reasoning)

The chain uses structured output (with_structured_output) to guarantee
the LLM returns a validated Pydantic model.
"""

from __future__ import annotations

from typing import List, Literal

from langchain_anthropic import ChatAnthropic
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda, RunnableParallel
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Output schema
# ---------------------------------------------------------------------------
class TaskClassificationOutput(BaseModel):
    task_type: Literal[
        "inventory_check",
        "order_processing",
        "supplier_evaluation",
        "logistics_optimization",
        "demand_forecasting",
        "anomaly_detection",
        "comprehensive_analysis",
    ] = Field(description="Primary supply chain task type")

    priority: Literal["low", "medium", "high", "critical"] = Field(
        description="Task urgency level"
    )

    agents_needed: List[
        Literal[
            "inventory_node",
            "order_node",
            "supplier_node",
            "logistics_node",
            "forecast_node",
            "anomaly_node",
        ]
    ] = Field(description="Agent nodes required to fulfil this task")

    execution_strategy: Literal["sequential", "parallel", "conditional"] = Field(
        description="How the agent nodes should be orchestrated"
    )

    reasoning: str = Field(
        description="Brief explanation of why this classification was chosen",
        max_length=300,
    )

    confidence: float = Field(
        ge=0.0, le=1.0,
        description="Classification confidence score between 0 and 1",
    )


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------
_SYSTEM_PROMPT = """\
You are a supply chain task router. Your job is to classify incoming tasks \
and determine the optimal agent execution plan.

Available agent nodes and their responsibilities:
- inventory_node   : stock levels, reorder triggers, turnover analysis
- order_node       : order processing, fulfillment rates, backlog management
- supplier_node    : supplier scorecards, risk flags, lead time analysis
- logistics_node   : shipment tracking, route optimization, delay resolution
- forecast_node    : demand forecasting, seasonality, model performance
- anomaly_node     : anomaly detection across all supply chain domains

Rules:
1. Always pick the minimum set of agents needed to answer the task.
2. Use "parallel" strategy when multiple independent agents are needed.
3. Assign "critical" priority for stockouts, shipment crises, or fraud signals.
4. Return ONLY valid JSON matching the requested schema.
"""

_HUMAN_TEMPLATE = """\
Task description: {task_description}

Additional context:
{context_str}

Classify this task and return a JSON object matching the schema.
"""


# ---------------------------------------------------------------------------
# Chain builder
# ---------------------------------------------------------------------------
def build_analysis_chain():
    """
    Build and return the task-analysis LCEL chain.

    Returns a Runnable that accepts:
        {"task_description": str, "context": dict | str}
    and produces a TaskClassificationOutput (via structured output).

    Usage::

        chain = build_analysis_chain()
        result = chain.invoke({
            "task_description": "We have 3 SKUs below reorder point and 2 delayed shipments",
            "context": {"warehouse_id": "WH-001"},
        })
        print(result.task_type)   # "comprehensive_analysis"
    """
    llm = ChatAnthropic(model="claude-opus-4-6", temperature=0.0, max_tokens=1024)
    structured_llm = llm.with_structured_output(TaskClassificationOutput)

    prompt = ChatPromptTemplate.from_messages([
        ("system", _SYSTEM_PROMPT),
        ("human", _HUMAN_TEMPLATE),
    ])

    # Pre-process: stringify context dict for the prompt
    def _prepare_input(inputs: dict) -> dict:
        ctx = inputs.get("context", {})
        ctx_str = ctx if isinstance(ctx, str) else str(ctx)
        return {
            "task_description": inputs["task_description"],
            "context_str": ctx_str,
        }

    chain = RunnableLambda(_prepare_input) | prompt | structured_llm
    return chain


# ---------------------------------------------------------------------------
# Parallel analysis chain — runs classification + risk scan simultaneously
# ---------------------------------------------------------------------------
def build_parallel_analysis_chain():
    """
    Extended chain that runs task classification and a quick risk pre-scan in parallel.

    Returns a Runnable producing:
        {
            "classification": TaskClassificationOutput,
            "risk_summary": str,
        }
    """
    classify_chain = build_analysis_chain()

    # Quick risk scan using plain text output
    risk_llm = ChatAnthropic(model="claude-opus-4-6", temperature=0.0, max_tokens=512)
    risk_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a supply chain risk analyst. In 2-3 sentences, identify the top risk signals in the task."),
        ("human", "Task: {task_description}\nContext: {context_str}"),
    ])

    def _prep(inputs: dict) -> dict:
        ctx = inputs.get("context", {})
        return {
            "task_description": inputs["task_description"],
            "context_str": ctx if isinstance(ctx, str) else str(ctx),
        }

    risk_chain = RunnableLambda(_prep) | risk_prompt | risk_llm

    parallel = RunnableParallel(
        classification=classify_chain,
        risk_summary=risk_chain,
    )
    return parallel
