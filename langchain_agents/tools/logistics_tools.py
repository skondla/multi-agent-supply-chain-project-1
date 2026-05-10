"""
LangChain tools for logistics and shipment operations.
"""

import json
import random
from datetime import datetime, timedelta
from typing import List, Optional

from langchain_core.tools import tool


@tool
def track_shipment(tracking_number: str) -> str:
    """
    Track the real-time location and status of a shipment.

    Args:
        tracking_number: Carrier tracking number.

    Returns:
        JSON with current location, status, and estimated delivery.
    """
    statuses = ["in_transit", "out_for_delivery", "delivered", "delayed", "customs_hold"]
    status = random.choice(statuses)
    carriers = ["FedEx", "UPS", "DHL", "USPS", "Amazon Logistics"]
    events = []
    for i in range(random.randint(2, 6)):
        ts = datetime.utcnow() - timedelta(hours=i * 12)
        events.append({
            "timestamp": ts.isoformat(),
            "location": random.choice(["Chicago, IL", "Memphis, TN", "Louisville, KY", "Dallas, TX"]),
            "description": random.choice([
                "Package received at facility",
                "Departed sort facility",
                "Out for delivery",
                "Delivery attempted",
            ]),
        })
    return json.dumps({
        "tracking_number": tracking_number,
        "carrier": random.choice(carriers),
        "status": status,
        "origin": "Los Angeles, CA",
        "destination": "New York, NY",
        "estimated_delivery": (datetime.utcnow() + timedelta(days=random.randint(0, 3))).strftime("%Y-%m-%d"),
        "weight_kg": round(random.uniform(0.5, 100), 2),
        "events": events,
        "is_delayed": status == "delayed",
    })


@tool
def optimize_shipping_route(
    origin: str,
    destination: str,
    weight_kg: float,
    priority: str = "standard",
) -> str:
    """
    Calculate the optimal shipping route and carrier selection.

    Args:
        origin: Origin location (city or warehouse ID).
        destination: Destination location.
        weight_kg: Total shipment weight in kilograms.
        priority: "standard" | "express" | "overnight".

    Returns:
        JSON with recommended carrier, route, cost, and transit days.
    """
    carrier_options = [
        {"carrier": "FedEx Ground", "transit_days": 5, "cost_per_kg": 2.50},
        {"carrier": "UPS 2nd Day", "transit_days": 2, "cost_per_kg": 5.20},
        {"carrier": "DHL Express", "transit_days": 1, "cost_per_kg": 9.80},
        {"carrier": "USPS Priority", "transit_days": 3, "cost_per_kg": 3.10},
    ]
    priority_filter = {
        "standard": lambda x: x["transit_days"] >= 3,
        "express": lambda x: x["transit_days"] <= 2,
        "overnight": lambda x: x["transit_days"] == 1,
    }.get(priority, lambda x: True)

    options = [c for c in carrier_options if priority_filter(c)]
    if not options:
        options = carrier_options

    # Sort by cost for standard; by speed for express/overnight
    options.sort(key=lambda x: x["cost_per_kg"] if priority == "standard" else x["transit_days"])
    recommended = options[0]
    return json.dumps({
        "origin": origin,
        "destination": destination,
        "weight_kg": weight_kg,
        "priority": priority,
        "recommended": {
            "carrier": recommended["carrier"],
            "transit_days": recommended["transit_days"],
            "estimated_cost_usd": round(recommended["cost_per_kg"] * weight_kg, 2),
            "estimated_delivery": (datetime.utcnow() + timedelta(days=recommended["transit_days"])).strftime("%Y-%m-%d"),
        },
        "alternatives": [
            {
                "carrier": o["carrier"],
                "transit_days": o["transit_days"],
                "estimated_cost_usd": round(o["cost_per_kg"] * weight_kg, 2),
            }
            for o in options[1:3]
        ],
    })


@tool
def get_delayed_shipments(days_overdue: int = 1, limit: int = 50) -> str:
    """
    Retrieve shipments that are past their estimated delivery date.

    Args:
        days_overdue: Minimum days past estimated delivery.
        limit: Maximum results.

    Returns:
        JSON list of delayed shipments with delay duration and customer impact.
    """
    delayed = []
    for i in range(random.randint(2, min(limit, 15))):
        delay_days = random.randint(days_overdue, days_overdue + 10)
        delayed.append({
            "shipment_id": f"SHIP-{random.randint(10000, 99999)}",
            "tracking_number": f"TRK-{random.randint(100000, 999999)}",
            "order_id": f"ORD-{random.randint(10000, 99999)}",
            "customer_id": f"CUST-{random.randint(1000, 9999)}",
            "carrier": random.choice(["FedEx", "UPS", "DHL"]),
            "days_overdue": delay_days,
            "last_known_location": random.choice(["Memphis, TN", "Louisville, KY", "Chicago, IL"]),
            "delay_reason": random.choice([
                "Weather disruption",
                "Customs clearance",
                "Carrier capacity constraints",
                "Address verification required",
            ]),
            "customer_notified": random.choice([True, False]),
        })
    return json.dumps({"delayed_shipments": delayed, "total_delayed": len(delayed)})


@tool
def create_freight_booking(
    origin: str,
    destination: str,
    cargo_type: str,
    weight_kg: float,
    volume_cbm: float,
    carrier: Optional[str] = None,
) -> str:
    """
    Book a freight shipment with a carrier.

    Args:
        origin: Pickup location.
        destination: Delivery location.
        cargo_type: "standard" | "hazmat" | "perishable" | "oversized".
        weight_kg: Total cargo weight.
        volume_cbm: Volume in cubic meters.
        carrier: Preferred carrier (auto-selected if not specified).

    Returns:
        JSON with booking confirmation and tracking number.
    """
    booking_id = f"BK-{random.randint(1000000, 9999999)}"
    tracking = f"TRK-{random.randint(100000, 999999)}"
    selected_carrier = carrier or random.choice(["FedEx Freight", "UPS Freight", "XPO Logistics"])
    return json.dumps({
        "booking_id": booking_id,
        "tracking_number": tracking,
        "carrier": selected_carrier,
        "origin": origin,
        "destination": destination,
        "cargo_type": cargo_type,
        "weight_kg": weight_kg,
        "volume_cbm": volume_cbm,
        "pickup_date": (datetime.utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        "estimated_delivery": (datetime.utcnow() + timedelta(days=random.randint(3, 10))).strftime("%Y-%m-%d"),
        "freight_cost_usd": round(weight_kg * random.uniform(1.5, 4.0) + volume_cbm * 50, 2),
        "status": "confirmed",
        "created_at": datetime.utcnow().isoformat(),
    })


LOGISTICS_TOOLS = [
    track_shipment,
    optimize_shipping_route,
    get_delayed_shipments,
    create_freight_booking,
]
