"""
LangChain tools for supplier evaluation and management.
"""

import json
import random
from datetime import datetime, timedelta
from typing import Optional

from langchain_core.tools import tool


@tool
def get_supplier_scorecard(supplier_id: str) -> str:
    """
    Retrieve a supplier's performance scorecard including quality, delivery, and cost metrics.

    Args:
        supplier_id: Unique supplier identifier.

    Returns:
        JSON scorecard with weighted overall score and individual KPIs.
    """
    quality = round(random.uniform(0.70, 0.99), 3)
    delivery = round(random.uniform(0.65, 0.98), 3)
    cost_idx = round(random.uniform(0.75, 1.10), 3)   # <1 means below benchmark
    responsiveness = round(random.uniform(0.60, 0.99), 3)
    # Weighted score: quality 35%, delivery 30%, cost 20%, responsiveness 15%
    overall = round(quality * 0.35 + delivery * 0.30 + (1 / cost_idx) * 0.20 + responsiveness * 0.15, 3)
    return json.dumps({
        "supplier_id": supplier_id,
        "overall_score": min(overall, 1.0),
        "grade": "A" if overall >= 0.90 else "B" if overall >= 0.75 else "C" if overall >= 0.60 else "D",
        "kpis": {
            "quality_rate": quality,
            "on_time_delivery_rate": delivery,
            "cost_competitiveness_index": cost_idx,
            "responsiveness_score": responsiveness,
        },
        "defect_rate_ppm": random.randint(100, 5000),
        "avg_lead_time_days": random.randint(3, 45),
        "ytd_orders": random.randint(10, 500),
        "evaluated_at": datetime.utcnow().isoformat(),
    })


@tool
def list_suppliers_by_category(
    category: str,
    min_score: float = 0.0,
    limit: int = 10,
) -> str:
    """
    List approved suppliers for a product category, ranked by scorecard.

    Args:
        category: Product category (e.g., "Electronics", "Raw Materials").
        min_score: Minimum overall score threshold (0–1).
        limit: Maximum suppliers to return.

    Returns:
        JSON list of suppliers with scores, ranked descending.
    """
    suppliers = []
    for i in range(random.randint(3, limit)):
        score = round(random.uniform(max(min_score, 0.5), 1.0), 3)
        suppliers.append({
            "supplier_id": f"SUP-{random.randint(1000, 9999)}",
            "name": f"Supplier {chr(65 + i)} Corp",
            "category": category,
            "overall_score": score,
            "country": random.choice(["US", "CN", "DE", "JP", "MX", "IN"]),
            "lead_time_days": random.randint(3, 30),
            "certifications": random.sample(["ISO9001", "ISO14001", "OHSAS18001", "RoHS"], k=random.randint(1, 3)),
            "active": True,
        })
    suppliers.sort(key=lambda x: x["overall_score"], reverse=True)
    return json.dumps({"suppliers": suppliers, "category": category, "total": len(suppliers)})


@tool
def flag_supplier_risk(supplier_id: str, risk_type: str, description: str) -> str:
    """
    Flag a supplier for a specific risk event (quality failure, delay, compliance).

    Args:
        supplier_id: Supplier to flag.
        risk_type: "quality" | "delivery" | "compliance" | "financial" | "geopolitical".
        description: Detailed description of the risk event.

    Returns:
        JSON with risk ticket ID and recommended actions.
    """
    valid_risks = {"quality", "delivery", "compliance", "financial", "geopolitical"}
    if risk_type not in valid_risks:
        return json.dumps({"error": f"Invalid risk_type. Must be one of: {valid_risks}"})

    severity_map = {
        "quality": "high",
        "delivery": "medium",
        "compliance": "critical",
        "financial": "high",
        "geopolitical": "medium",
    }
    ticket_id = f"RISK-{random.randint(10000, 99999)}"
    return json.dumps({
        "ticket_id": ticket_id,
        "supplier_id": supplier_id,
        "risk_type": risk_type,
        "severity": severity_map[risk_type],
        "description": description,
        "recommended_actions": [
            "Notify procurement team",
            "Identify backup supplier",
            "Review open purchase orders",
        ],
        "created_at": datetime.utcnow().isoformat(),
        "status": "open",
    })


@tool
def get_supplier_lead_times(supplier_id: str, category: Optional[str] = None) -> str:
    """
    Retrieve historical lead time statistics for a supplier.

    Args:
        supplier_id: Supplier identifier.
        category: Optionally scope to a product category.

    Returns:
        JSON with avg, p50, p90, p99 lead times in days.
    """
    base = random.randint(5, 30)
    return json.dumps({
        "supplier_id": supplier_id,
        "category": category or "all",
        "sample_size": random.randint(50, 500),
        "lead_time_days": {
            "min": base - random.randint(1, 3),
            "avg": base,
            "p50": base + random.randint(0, 2),
            "p90": base + random.randint(3, 8),
            "p99": base + random.randint(8, 15),
            "max": base + random.randint(15, 30),
        },
        "on_time_rate": round(random.uniform(0.75, 0.98), 3),
        "period": "last_90_days",
    })


SUPPLIER_TOOLS = [
    get_supplier_scorecard,
    list_suppliers_by_category,
    flag_supplier_risk,
    get_supplier_lead_times,
]
