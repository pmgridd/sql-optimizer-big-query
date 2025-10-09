"""Shared response models for all SQL optimization agents."""

from typing import List, Optional
from pydantic import BaseModel


class AgentResponse(BaseModel):
    """Minimal standardized response for all SQL optimization agents."""

    antipatterns: List[str] = []  # List of antipattern codes ["WCD001", "CDT001"]
    optimized_sql: Optional[str] = None  # Optimized SQL query
    explanation: Optional[str] = None  # Brief explanation of applied optimizations
