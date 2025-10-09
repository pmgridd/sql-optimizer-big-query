"""Standalone demo script for OpenAI Agents SQL Optimizer.

Run this script directly to test the agent without needing the web service.
"""

import asyncio
from src.openai_agents.basic_agent import optimize_query


async def main():
    """Run demo with example SQL queries."""
    print("=" * 80)
    print("OpenAI Agents SQL Optimizer - Demo")
    print("=" * 80)

    test_queries = [
        {
            "name": "Wildcard SELECT with ORDER BY",
            "sql": """
                SELECT *
                FROM `project.dataset.large_table`
                WHERE status = 'active'
                ORDER BY created_at
            """,
        },
        {
            "name": "COUNT DISTINCT on large table",
            "sql": """
                SELECT
                    category,
                    COUNT(DISTINCT user_id) as unique_users
                FROM `project.dataset.events`
                GROUP BY category
            """,
        },
        {
            "name": "UNION without ALL",
            "sql": """
                SELECT customer_id, order_date
                FROM `project.dataset.orders_2023`
                UNION
                SELECT customer_id, order_date
                FROM `project.dataset.orders_2024`
            """,
        },
    ]

    for i, test in enumerate(test_queries, 1):
        print(f"\n{'-' * 80}")
        print(f"Example {i}: {test['name']}")
        print(f"{'-' * 80}")
        print(f"Original Query:")
        print(test["sql"])
        print()

        try:
            response = await optimize_query(test["sql"].strip())

            print(f"Antipatterns Detected: {response.antipatterns}")
            print(f"\nOptimized SQL:")
            print(response.optimized_sql)
            print(f"\nExplanation:")
            print(response.explanation)

        except Exception as e:
            print(f"ERROR: {str(e)}")

    print("\n" + "=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
