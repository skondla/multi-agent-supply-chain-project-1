"""
LangSmith custom evaluators for the supply chain pipeline.

Evaluators
----------
- task_type_accuracy       : exact-match on predicted vs expected task_type
- priority_accuracy        : exact-match on predicted vs expected priority
- report_completeness      : checks required sections are present in final report
- action_items_quality     : scores the specificity and actionability of action items
- pipeline_latency         : flags runs exceeding SLA thresholds
- anomaly_severity_match   : checks predicted vs expected anomaly severity

Usage::

    from langchain_agents.evaluation.evaluators import run_classification_eval
    results = run_classification_eval()

Requires:
    LANGCHAIN_API_KEY, LANGCHAIN_PROJECT, ANTHROPIC_API_KEY env vars.
"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

import structlog
from langsmith import Client, evaluate
from langsmith.evaluation import EvaluationResult, EvaluationResults
from langsmith.schemas import Example, Run

from langchain_agents.chains.analysis_chain import build_analysis_chain

logger = structlog.get_logger()
_LANGSMITH_PROJECT = os.getenv("LANGCHAIN_PROJECT", "supply-chain-ai")


# ---------------------------------------------------------------------------
# Helper: LangSmith client
# ---------------------------------------------------------------------------
def _get_client() -> Client:
    api_key = os.getenv("LANGCHAIN_API_KEY")
    if not api_key:
        raise EnvironmentError("LANGCHAIN_API_KEY is not set.")
    return Client(api_key=api_key)


# ---------------------------------------------------------------------------
# Evaluator functions
# (signature: run: Run, example: Example) → EvaluationResult
# ---------------------------------------------------------------------------
def task_type_accuracy(run: Run, example: Example) -> EvaluationResult:
    """Exact-match evaluator for task_type classification."""
    predicted = (run.outputs or {}).get("task_type", "")
    expected = (example.outputs or {}).get("task_type", "")
    score = 1.0 if predicted == expected else 0.0
    return EvaluationResult(
        key="task_type_accuracy",
        score=score,
        comment=f"predicted={predicted!r}, expected={expected!r}",
    )


def priority_accuracy(run: Run, example: Example) -> EvaluationResult:
    """Exact-match evaluator for priority classification."""
    predicted = (run.outputs or {}).get("priority", "")
    expected = (example.outputs or {}).get("priority", "")
    score = 1.0 if predicted == expected else 0.0

    # Partial credit: adjacent priority level scores 0.5
    priority_order = ["low", "medium", "high", "critical"]
    if score < 1.0 and predicted in priority_order and expected in priority_order:
        if abs(priority_order.index(predicted) - priority_order.index(expected)) == 1:
            score = 0.5

    return EvaluationResult(
        key="priority_accuracy",
        score=score,
        comment=f"predicted={predicted!r}, expected={expected!r}",
    )


def report_completeness(run: Run, example: Example) -> EvaluationResult:
    """Check that the final report contains all required sections."""
    report: str = (run.outputs or {}).get("final_report", "")
    required_sections = [
        "## Executive Summary",
        "## Key Findings",
        "## Priority Actions",
        "## Next Steps",
    ]
    found = sum(1 for s in required_sections if s in report)
    score = found / len(required_sections)
    missing = [s for s in required_sections if s not in report]
    return EvaluationResult(
        key="report_completeness",
        score=score,
        comment=f"Found {found}/{len(required_sections)} sections. Missing: {missing}",
    )


def action_items_quality(run: Run, example: Example) -> EvaluationResult:
    """
    Heuristic scorer for action item quality:
    - At least 3 action items → 0.5 base score
    - Action items contain specific entities (SKU/ORD/PO/SUP IDs) → +0.25
    - Action items are ranked by priority → +0.25
    """
    action_items = (run.outputs or {}).get("action_items", [])
    if not action_items:
        return EvaluationResult(key="action_items_quality", score=0.0, comment="No action items")

    score = 0.0
    comment_parts = []

    # Base: at least 3 items
    if len(action_items) >= 3:
        score += 0.5
        comment_parts.append(f"{len(action_items)} action items (≥3)")
    else:
        comment_parts.append(f"Only {len(action_items)} action items (<3)")

    # Specificity: check for entity IDs
    entity_patterns = ["SKU-", "ORD-", "PO-", "SUP-", "SHIP-", "WH-"]
    all_text = " ".join(action_items)
    if any(p in all_text for p in entity_patterns):
        score += 0.25
        comment_parts.append("Contains specific entity IDs")

    # Priority ordering: first item should mention urgency words
    urgency_words = {"immediately", "urgent", "critical", "emergency", "asap", "now"}
    first_item_lower = action_items[0].lower() if action_items else ""
    if any(w in first_item_lower for w in urgency_words):
        score += 0.25
        comment_parts.append("First item is priority-ordered")

    return EvaluationResult(
        key="action_items_quality",
        score=round(score, 2),
        comment="; ".join(comment_parts),
    )


def pipeline_latency_sla(run: Run, example: Example) -> EvaluationResult:
    """Flag pipeline runs that exceed the 60-second SLA."""
    execution_ms = (run.outputs or {}).get("execution_time_ms", 0)
    sla_ms = 60_000
    within_sla = execution_ms <= sla_ms
    return EvaluationResult(
        key="pipeline_latency_sla",
        score=1.0 if within_sla else 0.0,
        comment=f"Execution: {execution_ms}ms, SLA: {sla_ms}ms",
    )


def anomaly_severity_match(run: Run, example: Example) -> EvaluationResult:
    """Exact-match on anomaly severity prediction."""
    anomalies = (run.outputs or {}).get("anomalies", [])
    predicted_severity = anomalies[0]["severity"] if anomalies else "none"
    expected_severity = (example.outputs or {}).get("severity", "none")
    score = 1.0 if predicted_severity == expected_severity else 0.0
    return EvaluationResult(
        key="anomaly_severity_match",
        score=score,
        comment=f"predicted={predicted_severity!r}, expected={expected_severity!r}",
    )


# ---------------------------------------------------------------------------
# LLM-as-judge evaluator (uses Claude Haiku for speed + cost)
# ---------------------------------------------------------------------------
def build_llm_judge_evaluator():
    """
    Returns an evaluator function that uses Claude Haiku to score report quality
    on a 0–1 scale.

    This is an LLM-as-judge pattern: the judge LLM scores the pipeline output
    against the input context.
    """
    from langchain_anthropic import ChatAnthropic
    from langchain_core.prompts import ChatPromptTemplate

    judge_llm = ChatAnthropic(model="claude-haiku-4-5-20251001", temperature=0.0, max_tokens=256)
    judge_prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are a supply chain expert evaluating an AI-generated report. "
            "Score the report from 0 to 10 on:\n"
            "- Accuracy and relevance to the task (0-4)\n"
            "- Actionability of recommendations (0-3)\n"
            "- Clarity and professional tone (0-3)\n"
            "Return ONLY a JSON object: {\"score\": <0-10>, \"reasoning\": \"<1 sentence>\"}"
        )),
        ("human", "Task: {task_type}\nReport:\n{report}"),
    ])
    judge_chain = judge_prompt | judge_llm

    def _llm_judge(run: Run, example: Example) -> EvaluationResult:
        report = (run.outputs or {}).get("final_report", "")
        task_type = (run.inputs or {}).get("task_type", "unknown")

        if not report:
            return EvaluationResult(key="llm_judge_quality", score=0.0, comment="No report generated")

        try:
            import json
            response = judge_chain.invoke({"task_type": task_type, "report": report[:3000]})
            result = json.loads(response.content)
            score = min(max(result.get("score", 0), 0), 10) / 10.0
            return EvaluationResult(
                key="llm_judge_quality",
                score=round(score, 2),
                comment=result.get("reasoning", ""),
            )
        except Exception as e:
            return EvaluationResult(key="llm_judge_quality", score=0.0, comment=f"Judge error: {e}")

    return _llm_judge


# ---------------------------------------------------------------------------
# Target functions (run the pipeline / chain being evaluated)
# ---------------------------------------------------------------------------
def _classification_target(inputs: Dict[str, Any]) -> Dict[str, Any]:
    """Target function for classification evaluation — runs the LCEL analysis chain."""
    chain = build_analysis_chain()
    result = chain.invoke(inputs)
    return {
        "task_type": result.task_type,
        "priority": result.priority,
        "agents_needed": result.agents_needed,
        "confidence": result.confidence,
    }


def _pipeline_target(inputs: Dict[str, Any]) -> Dict[str, Any]:
    """Target function for full pipeline evaluation."""
    from langchain_agents.pipelines.supply_chain_pipeline import SupplyChainPipeline
    pipeline = SupplyChainPipeline()
    result = pipeline.run(inputs)
    return result.to_dict()


# ---------------------------------------------------------------------------
# Evaluation runners
# ---------------------------------------------------------------------------
def run_classification_eval(
    dataset_name: str = "supply-chain-classification",
    experiment_prefix: str = "classification-eval",
) -> Any:
    """
    Run LangSmith evaluation on the task-classification chain.

    Returns:
        LangSmith ExperimentResults object.
    """
    logger.info("Starting classification evaluation", dataset=dataset_name)
    results = evaluate(
        _classification_target,
        data=dataset_name,
        evaluators=[task_type_accuracy, priority_accuracy],
        experiment_prefix=experiment_prefix,
        metadata={"model": "claude-opus-4-6", "component": "analysis_chain"},
    )
    logger.info("Classification evaluation complete", results=str(results))
    return results


def run_pipeline_eval(
    dataset_name: str = "supply-chain-classification",
    experiment_prefix: str = "pipeline-eval",
    max_concurrency: int = 2,
) -> Any:
    """
    Run LangSmith evaluation on the full end-to-end pipeline.

    Args:
        dataset_name: LangSmith dataset to evaluate against.
        experiment_prefix: Prefix for the experiment name in LangSmith.
        max_concurrency: Parallel evaluation threads (keep low to avoid rate limits).

    Returns:
        LangSmith ExperimentResults object.
    """
    logger.info("Starting pipeline evaluation", dataset=dataset_name)
    llm_judge = build_llm_judge_evaluator()
    results = evaluate(
        _pipeline_target,
        data=dataset_name,
        evaluators=[
            task_type_accuracy,
            priority_accuracy,
            report_completeness,
            action_items_quality,
            pipeline_latency_sla,
            llm_judge,
        ],
        experiment_prefix=experiment_prefix,
        max_concurrency=max_concurrency,
        metadata={"model": "claude-opus-4-6", "component": "full_pipeline"},
    )
    logger.info("Pipeline evaluation complete", results=str(results))
    return results


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys

    mode = sys.argv[1] if len(sys.argv) > 1 else "classification"
    if mode == "classification":
        run_classification_eval()
    elif mode == "pipeline":
        run_pipeline_eval()
    else:
        print(f"Unknown mode: {mode}. Use 'classification' or 'pipeline'.")
        sys.exit(1)
