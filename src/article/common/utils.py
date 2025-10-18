from src.article.common.constants import SQL_ANTIPATTERNS
from typing import Optional


def get_antipatterns_prompt(query: str) -> str:
    """Get antipatterns using a focused prompt."""
    antipattern_codes = ""
    for category, antipatterns in SQL_ANTIPATTERNS.items():
        for a_code, a_object in antipatterns.items():
            a_name = a_object["name"]
            antipattern_codes += f"{category}:{a_code} ({a_name})\n"
    antipattern_prompt = f"""Analyze this SQL query for antipatterns.
        For each antipattern found, provide the following information in plain text format:
        ```
        CODE: (use only one from the list below, don't use any other)
        NAME: (name of the antipattern)
        DESCRIPTION: (brief description)
        IMPACT: (High, Medium, or Low)
        LOCATION: (where in query)
        SUGGESTION: (how to fix)
        ```
        Available codes:
        {antipattern_codes}

        Query to analyze:
        {query}
        """
    return antipattern_prompt

