"""
LangChain / LangGraph / LangSmith agent pipelines for the Supply Chain AI Platform.

This package provides an alternative orchestration layer built on:
- LangChain   : Tool abstractions, LCEL chains, prompt templates
- LangGraph   : Stateful multi-agent graph with conditional routing
- LangSmith   : Tracing, evaluation datasets, and prompt management

Directory layout
----------------
langchain_agents/
├── state.py                    TypedDict shared across all graph nodes
├── tools/                      @tool-decorated supply chain operations
│   ├── inventory_tools.py
│   ├── order_tools.py
│   ├── supplier_tools.py
│   ├── logistics_tools.py
│   └── forecast_tools.py
├── graphs/                     LangGraph StateGraph definition
│   ├── nodes.py                Individual node functions
│   └── supply_chain_graph.py   Graph assembly + compilation
├── chains/                     LCEL chains (LangChain Expression Language)
│   ├── analysis_chain.py
│   └── report_chain.py
├── pipelines/                  End-to-end pipeline entry point
│   └── supply_chain_pipeline.py
└── evaluation/                 LangSmith datasets + evaluators
    ├── datasets.py
    └── evaluators.py
"""

from langchain_agents.pipelines.supply_chain_pipeline import SupplyChainPipeline

__all__ = ["SupplyChainPipeline"]
