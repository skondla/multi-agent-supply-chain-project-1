"""LangChain @tool-decorated supply chain operations."""

from langchain_agents.tools.inventory_tools import INVENTORY_TOOLS
from langchain_agents.tools.order_tools import ORDER_TOOLS
from langchain_agents.tools.supplier_tools import SUPPLIER_TOOLS
from langchain_agents.tools.logistics_tools import LOGISTICS_TOOLS
from langchain_agents.tools.forecast_tools import FORECAST_TOOLS

ALL_TOOLS = (
    INVENTORY_TOOLS
    + ORDER_TOOLS
    + SUPPLIER_TOOLS
    + LOGISTICS_TOOLS
    + FORECAST_TOOLS
)

__all__ = [
    "ALL_TOOLS",
    "INVENTORY_TOOLS",
    "ORDER_TOOLS",
    "SUPPLIER_TOOLS",
    "LOGISTICS_TOOLS",
    "FORECAST_TOOLS",
]
