"""
LangChain tools for order management operations.
"""

import json
import random
from datetime import datetime, timedelta
from typing import List, Optional

from langchain_core.tools import tool


@tool
def get_order_status(order_id: str) -> str:
    """
    Retrieve the current status and details of a supply chain order.

    Args:
        order_id: Unique order identifier.

    Returns:
        JSON with order status, line items, and shipment info.
    """
    statuses = ["pending", "confirmed", "processing", "shipped", "delivered", "cancelled"]
    status = random.choice(statuses)
    return json.dumps({
        "order_id": order_id,
        "status": status,
        "customer_id": f"CUST-{random.randint(1000, 9999)}",
        "order_date": (datetime.utcnow() - timedelta(days=random.randint(1, 30))).strftime("%Y-%m-%d"),
        "total_amount": round(random.uniform(100, 50000), 2),
        "currency": "USD",
        "line_items": random.randint(1, 15),
        "shipment_tracking": f"TRK-{random.randint(100000, 999999)}" if status in ("shipped", "delivered") else None,
        "estimated_delivery": (datetime.utcnow() + timedelta(days=random.randint(1, 7))).strftime("%Y-%m-%d"),
    })


@tool
def list_pending_orders(
    priority: Optional[str] = None,
    customer_id: Optional[str] = None,
    limit: int = 20,
) -> str:
    """
    List all orders currently in 'pending' or 'processing' state.

    Args:
        priority: Filter by priority ("low", "medium", "high", "critical").
        customer_id: Scope to a specific customer.
        limit: Maximum results to return.

    Returns:
        JSON list of pending orders sorted by creation date descending.
    """
    priorities = ["low", "medium", "high", "critical"]
    orders = []
    for i in range(min(limit, random.randint(5, 20))):
        orders.append({
            "order_id": f"ORD-{random.randint(10000, 99999)}",
            "customer_id": customer_id or f"CUST-{random.randint(1000, 9999)}",
            "priority": priority or random.choice(priorities),
            "status": random.choice(["pending", "processing"]),
            "total_amount": round(random.uniform(500, 100000), 2),
            "created_at": (datetime.utcnow() - timedelta(hours=random.randint(1, 72))).isoformat(),
            "sku_count": random.randint(1, 20),
        })
    return json.dumps({"orders": orders, "total": len(orders)})


@tool
def process_order(order_id: str, action: str, notes: Optional[str] = None) -> str:
    """
    Process an order action: confirm, allocate inventory, or cancel.

    Args:
        order_id: Target order ID.
        action: One of "confirm", "allocate", "cancel", "expedite".
        notes: Optional processing notes.

    Returns:
        JSON with updated order state and action result.
    """
    valid_actions = {"confirm", "allocate", "cancel", "expedite"}
    if action not in valid_actions:
        return json.dumps({"error": f"Invalid action. Must be one of: {valid_actions}"})

    result_status = {
        "confirm": "confirmed",
        "allocate": "processing",
        "cancel": "cancelled",
        "expedite": "expedited",
    }[action]

    return json.dumps({
        "order_id": order_id,
        "action": action,
        "previous_status": "pending",
        "new_status": result_status,
        "processed_at": datetime.utcnow().isoformat(),
        "notes": notes,
        "success": True,
    })


@tool
def calculate_order_fulfillment_rate(days: int = 30) -> str:
    """
    Calculate the order fulfillment rate over a rolling window.

    Args:
        days: Rolling window in days.

    Returns:
        JSON with fulfillment_rate, on_time_rate, and breakdown by priority.
    """
    total = random.randint(200, 1000)
    fulfilled = int(total * random.uniform(0.85, 0.98))
    on_time = int(fulfilled * random.uniform(0.80, 0.95))
    return json.dumps({
        "period_days": days,
        "total_orders": total,
        "fulfilled_orders": fulfilled,
        "fulfillment_rate": round(fulfilled / total, 4),
        "on_time_rate": round(on_time / total, 4),
        "avg_processing_hours": round(random.uniform(2, 48), 1),
        "by_priority": {
            "critical": round(random.uniform(0.95, 1.0), 4),
            "high": round(random.uniform(0.90, 0.98), 4),
            "medium": round(random.uniform(0.85, 0.95), 4),
            "low": round(random.uniform(0.80, 0.92), 4),
        },
    })


ORDER_TOOLS = [
    get_order_status,
    list_pending_orders,
    process_order,
    calculate_order_fulfillment_rate,
]
