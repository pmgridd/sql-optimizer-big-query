from typing import List
from clickhouse_connect.driver.client import Client as ClickHouseClient
from src.article.tools.tools import DbTool  
import json
import time


class ClickHouseAITools(DbTool):
    """
    Concrete implementation of DbTool for ClickHouse.

    Provides database introspection, table metadata extraction, and
    safe query execution using the clickhouse-connect client.
    """

    def __init__(self, clickhouse_client: ClickHouseClient):
        """
        Initialize ClickHouseAITools with an existing ClickHouse client.

        Args:
            clickhouse_client (ClickHouseClient): Active ClickHouse client.
        """
        self.client: ClickHouseClient = clickhouse_client

    def get_available_databases(self) -> List[str]:
        """
        Retrieve all databases available in ClickHouse.

        Returns:
            List[str]: List of database names.
        """
        result = self.client.query("SHOW DATABASES").result_rows
        return [row[0] for row in result]

    def get_available_tables(self, database: str) -> List[str]:
        """
        Retrieve all tables in a given database.

        Args:
            database (str): Database name.

        Returns:
            List[str]: List of table names in the database.
        """
        result = self.client.query(f"SHOW TABLES FROM {database}").result_rows
        return [row[0] for row in result]

    def get_table_metadata(self, database: str, table: str) -> str:
        """
        Get detailed metadata for a specified table, 
        types, engine, row count, total bytes, and partitions.

        Args:
            database (str): Database name.
            table (str): Table name.

        Returns:
            str: JSON string with table metadata.
        """

        # Table-level info
        table_info = list(self.client.query(f"""
            SELECT
                engine,
                engine_full,
                total_rows,
                total_bytes,
                total_bytes_uncompressed,
                comment,
                create_table_query
            FROM system.tables
            WHERE database = '{database}' AND name = '{table}'
        """).named_results())

        # Partition info
        partitions_count = self.client.query(f"""
            SELECT COUNT() AS partitions
            FROM system.parts
            WHERE database = '{database}' AND table = '{table}' AND active
        """).first_item or 0

        metadata = {
            "database": database,
            "table": table,
            "engine": table_info[0]["engine"] if table_info else None,
            "engine_full": table_info[0]["engine_full"] if table_info else None,
            "comment": table_info[0]["comment"] if table_info else None,
            "total_rows": table_info[0]["total_rows"] if table_info else 0,
            "total_bytes": table_info[0]["total_bytes"] if table_info else 0,
            "partitions_count": partitions_count,
            "create_statement": table_info[0]["create_table_query"] if table_info else "",
        }

        if not table_info:
            metadata["error"] = f"Table {database}.{table} not found."

        return json.dumps(metadata, indent=2)

    def execute_sql_query_statistic(self, query: str) -> str:
        """
        Execute a SQL query safely and return summarized statistics including
        """
        forbidden = ["drop ", "truncate ", "delete ", "alter "]
        query_lower = query.strip().lower()
        if any(f in query_lower for f in forbidden):
            raise ValueError("Dangerous SQL command detected — only read-only queries allowed.")

        start_time = time.time()
        result = self.client.query(query)
        end_time = time.time()

        rows_scanned = getattr(result, "rows_scanned", None)
        bytes_scanned = getattr(result, "bytes_scanned", None)
        elapsed = getattr(result, "elapsed", None)
        return f"""
        Query Runtime Statistics:
         - columns_returned: {len(result.column_names)}
         - rowcount: {len(result.result_rows)}
         - rows_scanned: {rows_scanned if rows_scanned is not None else "unknown"}
         - bytes_scanned: {bytes_scanned if bytes_scanned is not None else "unknown"}
         - execution_time_milisec: {elapsed if elapsed is not None else str((end_time - start_time) * 1000)}
        """
