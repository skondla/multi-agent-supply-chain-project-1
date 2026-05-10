"""
LangChain tools for inventory management operations.

Each @tool function maps to a real database/service call.
In production these call the async SQLAlchemy layer; here we provide
the LangChain-compatible sync wrappers with realistic stub logic.
"""

import json
import random
from datetime import datetime, timedelta
from typing import Optional

from langchain_core.tools import tool


@tool
def check_inventory_level(sku: str, warehouse_id: Optional[str] = None) -> str:
    """
    Check the current inventory level for a product SKU.

    Args:
        sku: Product stock-keeping unit identifier.
        warehouse_id: Optional warehouse to scope the query.

    Returns:
        JSON string with quantity_on_hand, reorder_point, status.
    """
    # Production: query SQLAlchemy inventory model
    qty = random.randint(0, 500)
    reorder_point = random.randint(50, 100)
    status = "adequate" if qty > reorder_point else ("low" if qty > 0 else "out_of_stock")
    result = {
        "sku": sku,
        "warehouse_id": warehouse_id or "WH-001",
        "quantity_on_hand": qty,
        "reorder_point": reorder_point,
        "status": status,
        "last_updated": datetime.utcnow().isoformat(),
    }
    return json.dumps(result)


@tool
def get_low_stock_items(
    warehouse_id: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 50,
) -> str:
    """
    Retrieve all inventory items that have fallen below their reorder point.

    Args:
        warehouse_id: Scope to a specific warehouse.
        category: Filter by product category.
        limit: Maximum number of items to return.

    Returns:
        JSON list of low-stock items with reorder recommendations.
    """
    categories = category.split(",") if category else ["Electronics", "Furniture", "Apparel"]
    items = []
    for i in range(min(limit, random.randint(3, 12))):
        cat = random.choice(categories)
        qty = random.randint(0, 49)
        reorder = random.randint(50, 150)
        items.append({
            "sku": f"SKU-{random.randint(1000, 9999)}",
            "name": f"Product {i + 1}",
            "category": cat,
            "warehouse_id": warehouse_id or "WH-001",
            "quantity_on_hand": qty,
            "reorder_point": reorder,
            "recommended_order_qty": (reorder - qty) * 2,
            "days_until_stockout": max(1, qty // max(1, random.randint(1, 5))),
        })
    return json.dumps({"low_stock_items": items, "total": len(items)})


@tool
def create_reorder_request(
    sku: str,
    quantity: int,
    supplier_id: str,
    priority: str = "normal",
) -> str:
    """
    Create a purchase order / reorder request for a SKU.

    Args:
        sku: Product to reorder.
        quantity: Units to order.
        supplier_id: Preferred supplier.
        priority: "normal" | "urgent" | "critical".

    Returns:
        JSON with purchase_order_id and estimated delivery date.
    """
    po_id = f"PO-{random.randint(100000, 999999)}"
    lead_days = {"normal": 7, "urgent": 3, "critical": 1}.get(priority, 7)
    eta = (datetime.utcnow() + timedelta(days=lead_days)).strftime("%Y-%m-%d")
    return json.dumps({
        "purchase_order_id": po_id,
        "sku": sku,
        "quantity": quantity,
        "supplier_id": supplier_id,
        "priority": priority,
        "estimated_delivery": eta,
        "status": "submitted",
        "created_at": datetime.utcnow().isoformat(),
    })


@tool
def get_inventory_turnover(sku: str, days: int = 30) -> str:
    """
    Calculate inventory turnover rate for a SKU over a given period.

    Args:
        sku: Product SKU.
        days: Lookback window in days.

    Returns:
        JSON with turnover_rate, sold_units, and avg_inventory.
    """
    sold = random.randint(100, 1000)
    avg_inv = random.randint(200, 800)
    turnover = round(sold / max(avg_inv, 1), 2)
    return json.dumps({
        "sku": sku,
        "period_days": days,
        "units_sold": sold,
        "avg_inventory": avg_inv,
        "turnover_rate": turnover,
        "interpretation": (
            "high" if turnover > 4 else "medium" if turnover > 2 else "low"
        ),
    })


INVENTORY_TOOLS = [
    check_inventory_level,
    get_low_stock_items,
    create_reorder_request,
    get_inventory_turnover,
]
