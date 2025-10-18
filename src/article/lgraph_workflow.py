from flask import Flask, render_template
from flask_sock import Sock
import json
import asyncio
from langgraph.graph import END, StateGraph
from src.article.common.env_setup import create_llm
from src.article.common.utils import *

from src.article.tools.clickhouse_ai_tools import ClickHouseAITools
from src.article.tools.web_search_tools import WebSearchTools
from src.article.tools.tools import DbTool, SearchTool
from clickhouse_connect import get_client
from clickhouse_connect.driver.client import Client as ClickHouseClient
from langchain.agents import Tool, initialize_agent
from langchain.agents import AgentType  # for agent type

from pydantic import BaseModel
from src.article.agents.langchain import LangchainSqlAgents
from src.article.agents.basic import BaseStaticSqlAgents
from src.article.model import SqlImprovementState
from typing_extensions import TypedDict
from typing import Optional
from dataclasses import dataclass, field
from typing import Optional, List, Callable


@dataclass
class Node:
    name: str
    func: Callable[[SqlImprovementState], SqlImprovementState]
    next_node: Optional[str] = None  # Linear workflow, single next node


class StaticSqlWorkflow:
    """
    Linear, static LangGraph-style workflow with human-in-the-loop option.
    """
    def __init__(self):
        self.nodes: Dict[str, Node] = {}
        self.entry_point: Optional[str] = None

    def add_node(self, name: str, func: Callable[[SqlImprovementState], SqlImprovementState], next_node: Optional[str] = None):
        self.nodes[name] = Node(name=name, func=func, next_node=next_node)

    def set_entry_point(self, name: str):
        self.entry_point = name

    def run(self, initial_state: SqlImprovementState) -> SqlImprovementState:
        if not self.entry_point:
            raise ValueError("Entry point not set.")

        state = initial_state
        current_node_name = self.entry_point

        while current_node_name:
            node = self.nodes[current_node_name]
            print(f"--- Running node: {node.name} ---")
            state = node.func(state)

            if state.error:
                print(f"Error in node '{node.name}': {state.error}")
                return state

            # Human-in-the-loop after summarizer
            if node.name == "summarizer_agent":
                response = input("Do you want to iterate again with optimized SQL? (y/n): ").strip().lower()
                if response == "y":
                    print("User chose to iterate. Setting optimized SQL as new input SQL...")
                    state.sql = state.optimized_sql
                    state.agent_reasoning_log.append("User chose to iterate. Setting optimized SQL as new input SQL...")
                    current_node_name = "run_metadata_exraction_agent"  # repeat workflow
                    continue
                else:
                    print("Ending workflow as per user choice.")
                    break

            current_node_name = node.next_node

        return state
