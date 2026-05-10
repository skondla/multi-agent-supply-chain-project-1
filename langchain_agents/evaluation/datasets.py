"""
LangSmith evaluation dataset creation.

Each function creates (or returns existing) a LangSmith Dataset
populated with golden-set examples for a specific pipeline component.

Datasets
--------
- supply-chain-classification  : task_description → expected task_type + priority
- supply-chain-inventory       : inventory context → expected reorder recommendations
- supply-chain-anomaly         : transaction data → expected anomaly severity + type

Usage::

    python -m langchain_agents.evaluation.datasets

This will upsert all three datasets into your LangSmith project.

Requires:
    LANGCHAIN_API_KEY and LANGCHAIN_PROJECT environment variables.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

import structlog
from langsmith import Client

logger = structlog.get_logger()

_LANGSMITH_PROJECT = os.getenv("LANGCHAIN_PROJECT", "supply-chain-ai")


# ---------------------------------------------------------------------------
# Dataset: task classification
# ---------------------------------------------------------------------------
CLASSIFICATION_EXAMPLES: List[Dict[str, Any]] = [
    {
        "inputs": {
            "task_description": "Three SKUs have dropped below their reorder point. Trigger immediate reorder.",
            "context": {"warehouse_id": "WH-001"},
        },
        "outputs": {
            "task_type": "inventory_check",
            "priority": "high",
        },
    },
    {
        "inputs": {
            "task_description": "An inbound shipment from Supplier SUP-1234 is 5 days late. Customer order ORD-9876 is at risk.",
            "context": {"supplier_id": "SUP-1234", "order_id": "ORD-9876"},
        },
        "outputs": {
            "task_type": "logistics_optimization",
            "priority": "critical",
        },
    },
    {
        "inputs": {
            "task_description": "Generate a 30-day demand forecast for the Electronics category.",
            "context": {"category": "Electronics"},
        },
        "outputs": {
            "task_type": "demand_forecasting",
            "priority": "medium",
        },
    },
    {
        "inputs": {
            "task_description": "Review all pending orders and process any that have been waiting over 24 hours.",
            "context": {"hours_threshold": 24},
        },
        "outputs": {
            "task_type": "order_processing",
            "priority": "medium",
        },
    },
    {
        "inputs": {
            "task_description": "Unusual order volume detected — possible fraud or data error. Investigate immediately.",
            "context": {"alert_type": "order_volume_spike"},
        },
        "outputs": {
            "task_type": "anomaly_detection",
            "priority": "critical",
        },
    },
    {
        "inputs": {
            "task_description": "Monthly supply chain health review: inventory, orders, supplier scorecards, and forecasts.",
            "context": {"report_period": "monthly"},
        },
        "outputs": {
            "task_type": "comprehensive_analysis",
            "priority": "low",
        },
    },
    {
        "inputs": {
            "task_description": "Supplier SUP-5678 quality score has dropped below 0.70. Evaluate and find alternatives.",
            "context": {"supplier_id": "SUP-5678", "current_score": 0.68},
        },
        "outputs": {
            "task_type": "supplier_evaluation",
            "priority": "high",
        },
    },
    {
        "inputs": {
            "task_description": "Optimise freight routing for 50 pending outbound shipments to reduce cost by 15%.",
            "context": {"shipment_count": 50, "cost_reduction_target": 0.15},
        },
        "outputs": {
            "task_type": "logistics_optimization",
            "priority": "medium",
        },
    },
]


# ---------------------------------------------------------------------------
# Dataset: inventory recommendations
# ---------------------------------------------------------------------------
INVENTORY_EXAMPLES: List[Dict[str, Any]] = [
    {
        "inputs": {
            "sku": "SKU-1001",
            "quantity_on_hand": 15,
            "reorder_point": 100,
            "avg_daily_sales": 12,
        },
        "outputs": {
            "should_reorder": True,
            "urgency": "critical",
            "recommended_action": "Emergency reorder — stockout in < 2 days",
        },
    },
    {
        "inputs": {
            "sku": "SKU-2002",
            "quantity_on_hand": 450,
            "reorder_point": 100,
            "avg_daily_sales": 8,
        },
        "outputs": {
            "should_reorder": False,
            "urgency": "none",
            "recommended_action": "No action required — 56 days of stock remaining",
        },
    },
    {
        "inputs": {
            "sku": "SKU-3003",
            "quantity_on_hand": 95,
            "reorder_point": 100,
            "avg_daily_sales": 15,
        },
        "outputs": {
            "should_reorder": True,
            "urgency": "high",
            "recommended_action": "Reorder now — below reorder point, 6 days remaining",
        },
    },
]


# ---------------------------------------------------------------------------
# Dataset: anomaly detection quality
# ---------------------------------------------------------------------------
ANOMALY_EXAMPLES: List[Dict[str, Any]] = [
    {
        "inputs": {
            "entity_type": "order",
            "detected_value": 95000.0,
            "expected_max": 5000.0,
            "anomaly_score": -0.78,
        },
        "outputs": {
            "severity": "critical",
            "type": "unusual_order_volume",
            "recommended_action": "Investigate immediately",
        },
    },
    {
        "inputs": {
            "entity_type": "shipment",
            "detected_value": 6.5,
            "expected_max": 3.0,
            "anomaly_score": -0.35,
        },
        "outputs": {
            "severity": "medium",
            "type": "delivery_time_spike",
            "recommended_action": "Monitor closely",
        },
    },
    {
        "inputs": {
            "entity_type": "inventory",
            "detected_value": -250.0,
            "expected_max": 0.0,
            "anomaly_score": -0.91,
        },
        "outputs": {
            "severity": "critical",
            "type": "unexplained_shrinkage",
            "recommended_action": "Investigate immediately — potential theft or data error",
        },
    },
]


# ---------------------------------------------------------------------------
# Dataset creation helpers
# ---------------------------------------------------------------------------
def _get_client() -> Client:
    api_key = os.getenv("LANGCHAIN_API_KEY")
    if not api_key:
        raise EnvironmentError("LANGCHAIN_API_KEY is not set.")
    return Client(api_key=api_key)


def create_classification_dataset(dataset_name: str = "supply-chain-classification") -> str:
    """
    Create or update the task-classification evaluation dataset in LangSmith.

    Returns:
        Dataset ID string.
    """
    client = _get_client()

    try:
        dataset = client.read_dataset(dataset_name=dataset_name)
        logger.info("Dataset already exists, will add missing examples", name=dataset_name)
    except Exception:
        dataset = client.create_dataset(
            dataset_name=dataset_name,
            description="Golden-set examples for supply chain task classification accuracy.",
        )
        logger.info("Dataset created", name=dataset_name, id=str(dataset.id))

    existing = {e.inputs.get("task_description") for e in client.list_examples(dataset_id=dataset.id)}
    new_examples = [
        e for e in CLASSIFICATION_EXAMPLES
        if e["inputs"]["task_description"] not in existing
    ]
    if new_examples:
        client.create_examples(
            inputs=[e["inputs"] for e in new_examples],
            outputs=[e["outputs"] for e in new_examples],
            dataset_id=dataset.id,
        )
        logger.info("Examples added", dataset=dataset_name, count=len(new_examples))

    return str(dataset.id)


def create_inventory_dataset(dataset_name: str = "supply-chain-inventory") -> str:
    """Create or update the inventory recommendation dataset."""
    client = _get_client()

    try:
        dataset = client.read_dataset(dataset_name=dataset_name)
    except Exception:
        dataset = client.create_dataset(
            dataset_name=dataset_name,
            description="Golden-set examples for inventory reorder recommendation accuracy.",
        )

    client.create_examples(
        inputs=[e["inputs"] for e in INVENTORY_EXAMPLES],
        outputs=[e["outputs"] for e in INVENTORY_EXAMPLES],
        dataset_id=dataset.id,
    )
    logger.info("Inventory dataset upserted", name=dataset_name)
    return str(dataset.id)


def create_anomaly_dataset(dataset_name: str = "supply-chain-anomaly") -> str:
    """Create or update the anomaly detection evaluation dataset."""
    client = _get_client()

    try:
        dataset = client.read_dataset(dataset_name=dataset_name)
    except Exception:
        dataset = client.create_dataset(
            dataset_name=dataset_name,
            description="Golden-set examples for anomaly detection severity classification.",
        )

    client.create_examples(
        inputs=[e["inputs"] for e in ANOMALY_EXAMPLES],
        outputs=[e["outputs"] for e in ANOMALY_EXAMPLES],
        dataset_id=dataset.id,
    )
    logger.info("Anomaly dataset upserted", name=dataset_name)
    return str(dataset.id)


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("Creating LangSmith evaluation datasets...")
    d1 = create_classification_dataset()
    d2 = create_inventory_dataset()
    d3 = create_anomaly_dataset()
    print(f"  classification : {d1}")
    print(f"  inventory      : {d2}")
    print(f"  anomaly        : {d3}")
    print("Done.")
