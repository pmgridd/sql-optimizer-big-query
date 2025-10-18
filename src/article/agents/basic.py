from src.article.model import SqlImprovementState
from pydantic import BaseModel
from typing import Any, Optional
from abc import ABC, abstractmethod
import json
import time
from src.article.common.utils import get_antipatterns_prompt

# Static agents that do not use tools dynamicall - work with llm directly.
class BaseStaticSqlAgents(ABC):

    def __init__(self, llm):
        self.llm = llm

    def summarizer_agent(self, input: SqlImprovementState) -> SqlImprovementState:
        """
        Run the summarization agent to create a summary of the SQL query, context, and improvements.
        """
        print("--- Node: Summarizing SQL Query and Context ---")
        input.agent_reasoning_log.append("Generating comprehensive summary and recommendations...")

        prompt_parts = [
            f"Original SQL Query:\n{input.sql}\n",
            f"Tables Info:\n{input.tables_info}\n" if input.tables_info else "",
            f"Detected Antipatterns:\n{json.dumps(input.antipatterns, indent=2)}\n" if input.antipatterns else "",
            f"Improvements so far:\n{json.dumps(input.improvements, indent=2)}\n" if input.improvements else "",
            "Produce a comprehensive summary including:\n"
            "- Execution summary of the SQL in a form of consice bullet points which are the most revelant to this sql\n"
            "- Optimized SQL if possible\n"
            "- Recommendations and TODO items for further improvements\n"
            "Respond ONLY with JSON containing keys: 'optimized_sql', 'summary'. No additional text."
        ]
        prompt = "\n".join(prompt_parts)

        try:
            # Get response from LLM
            response_text = self.llm.invoke(prompt).content.strip()

            if not response_text:
                raise ValueError("LLM returned empty response.")

            # Try parsing JSON safely
            try:
                output_json = json.loads(response_text)
            except json.JSONDecodeError:
                # Try to extract JSON substring
                import re
                match = re.search(r"\{.*\}", response_text, re.DOTALL)
                if match:
                    output_json = json.loads(match.group())
                else:
                    # fallback: put raw text into summary
                    input.summary = response_text
                    input.optimized_sql = ""
                    input.agent_reasoning_log.append("Used raw text because JSON parsing failed.")
                    return input

            # Update state
            input.optimized_sql = output_json.get("optimized_sql", "")
            input.summary = output_json.get("summary", "")
            input.agent_reasoning_log.append("Summary generated successfully.")

        except Exception as e:
            input.error = f"Failed to generate summary: {str(e)}"
            input.agent_reasoning_log.append(f"Error in summarizer_agent: {str(e)}")
            print(f"Summarizer agent failed: {e}")

        return input


    def antipattern_detection_agent(self, input: SqlImprovementState) -> SqlImprovementState:
            """
            Uses an LLM to analyze the SQL query and detect antipatterns based on a structured prompt.
            Updates the state with detected antipatterns and logs reasoning steps.
            """
            print("--- Node: Detecting Antipatterns ---")
            input.agent_reasoning_log.append("Analyzing query for known antipatterns...")
            
            prompt = get_antipatterns_prompt(input.sql)
            
            try:
                response_text = self.llm.invoke(prompt).content
                
                # --- Parse the plain-text response into a list of dictionaries ---
                antipatterns: List[dict] = []
                blocks = response_text.strip().split('CODE:')[1:]  # Skip any header text
                
                for block in blocks:
                    lines = block.strip().split('\n')
                    ap_dict = {"code": lines[0].strip()}  # First line is the code snippet
                    for line in lines[1:]:
                        if ':' in line:
                            key, value = line.split(':', 1)
                            key = key.strip().lower().replace(' ', '_')
                            ap_dict[key] = value.strip()
                    antipatterns.append(ap_dict)
                
                input.antipatterns = antipatterns
                input.agent_reasoning_log.append(f"set of {len(antipatterns)} antipatterns detected successfully. ")
                
            except Exception as e:
                input.error = f"Failed to parse antipatterns: {e}"
                input.agent_reasoning_log.append(f"Error parsing antipatterns: {e}")
                print(f"Error parsing antipatterns: {e}")

            return input


# ReAct, CodeAct stlyle agents for SQL improvement with dynamic tool usage.
class BaseDynamicSqlAgents(ABC):

    def run_metadata_exraction_agent(self, input: SqlImprovementState) -> SqlImprovementState:
        """
        Run the metadata extraction agent to gather necessary table metadata.

        Args:
            input (SqlImprovementState): Current state including SQL query and context.

        Returns:
            SqlImprovementState: Updated state with extracted metadata.
        """
        # Implementation of the metadata extraction agent
        pass

    def run_web_research_agent(self, input: SqlImprovementState) -> SqlImprovementState:
        """
        Run the web research agent to gather additional context from the web.

        Args:
            input (SqlImprovementState): Current state including SQL query and context.
        Returns:
            SqlImprovementState: Updated state with web research findings.
        """
        # Implementation of the web research agent
        pass