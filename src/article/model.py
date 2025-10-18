from typing_extensions import TypedDict
from typing import Optional
from dataclasses import dataclass, field
from typing import Optional, List

@dataclass
class SqlImprovementState:
    sql: str
    tables_info: str = ""
    antipatterns: List[dict] = field(default_factory=list)
    improvements: List[str] = field(default_factory=list)
    agent_reasoning_log: List[str] = field(default_factory=list)
    summary: Optional[str] = None
    optimized_sql: str = ""
    attempt: int = 0
    error: Optional[str] = None

