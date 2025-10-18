from typing import Any, Optional
from abc import ABC, abstractmethod
import json
import time

class SearchTool(ABC):
    """
    Abstract base class defining a standard interface for web search tools.
    """

    @abstractmethod
    def search(self, query: str, num_results: int = 10) -> Any:
        pass

    @abstractmethod
    def get_page_content(self, url: str) -> str:
        pass

class DbTool(ABC):
    """
    Abstract base class defining a standard interface for AI database tools.

    This class outlines essential database introspection and query methods
    that any concrete implementation (e.g., ClickHouse, DuckDB, SQLite)
    must provide.

    Each method should safely interact with the target database and return
    structured or serialized information suitable for AI agents or automation.
    """

    @abstractmethod
    def get_available_databases(self) -> list[str]:
        """
        Retrieve a list of all available databases in the connected system.

        Returns:
            list[str]: A list of database names available to the user.
        """
        pass

    @abstractmethod
    def get_available_tables(self, database: str) -> list[str]:
        """
        Retrieve all tables within a specified database.

        Args:
            database (str): The database name.

        Returns:
            list[str]: A list of table names within the given database.
        """
        pass

    @abstractmethod
    def get_table_metadata(self, database: str, table: str) -> str:
        """
        Get detailed metadata for a given table.

        This may include schema, column definitions, data types,
        storage engine, size, and partitioning details.

        Args:
            database (str): The name of the database.
            table (str): The name of the table.

        Returns:
            str: A serialized LLM-compatible string containing metadata details.
        """
        pass

    @abstractmethod
    def execute_sql_query_statistic(self, query: str) -> str:
        """
        Execute a SQL query and return summary statistics.

        Implementations should ensure queries are safe (e.g., read-only)
        and may include aggregate data such as row counts, min/max values,
        or execution timing.

        Args:
            query (str): The SQL query string to execute.

        Returns:
            str: A serialized LLM-compatible result summarizing query statistics.
        """
        pass
