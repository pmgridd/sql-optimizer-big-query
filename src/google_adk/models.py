"""Data models for Google ADK SQL optimization agent."""

from typing import List, Optional
from pydantic import BaseModel


class ColumnInfo(BaseModel):
    """Information about a table column."""

    column_name: str
    column_type: str


class SchemaInfo(BaseModel):
    """Contains table schema and statistics information."""

    table_name: str
    dataset_name: str
    gcp_project_name: str
    columns: List[ColumnInfo]
    row_count: Optional[int] = None
    size_bytes: Optional[int] = None


class QueryInfo(BaseModel):
    """Contains the original SQL plus multiple SchemaInfo for all tables referenced in the query."""

    sql: str
    tables: List[SchemaInfo]


class QueryStats(BaseModel):
    """Contains table schema and statistics information for a BigQuery job."""

    total_bytes_processed: int
    total_bytes_billed: int
    billing_tier: int
    execution_time_seconds: float
    cache_hit: bool
    num_dml_affected_rows: int
    sql: str


class Antipattern(BaseModel):
    """Represents a single identified SQL antipattern."""

    code: str
    name: str
    description: str
    impact: str
    category: str
    location: str


class QueryAnalysis(BaseModel):
    """Contains the original SQL plus multiple Antipattern objects for all antipatterns identified in the query."""

    sql: str
    antipatterns: List[Antipattern]
    total_antipatterns: int
    high_impact: int
    medium_impact: int
    low_impact: int


class ProposedImprovement(BaseModel):
    """A single proposed improvement to the original query."""

    improved_sql: str
    rationale: str


class QuerySuggestions(BaseModel):
    """Contains the original SQL plus multiple ProposedImprovements."""

    original_sql: str
    improvements: List[ProposedImprovement]


class BestQueryChoice(BaseModel):
    """Holds the final chosen SQL from among original or improved variants."""

    chosen_sql: str
    justification: str
