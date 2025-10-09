"""Google ADK SQL Optimizer main entry point with REST API."""

import signal
import asyncio
import logging
import json

from quart import Quart, request, jsonify
from src.google_adk.basic_agent import create_standalone_agent
from src.google_adk.multi_agent import optimize_with_multi_agent
from src.common.env_setup import setup_aiplatform
from google.adk.runners import InMemoryRunner
from google.genai import types


credentials = setup_aiplatform()
app = Quart(__name__)
logger = logging.getLogger(__name__)

# Create the agent once at startup
adk_agent = create_standalone_agent(credentials=credentials)


@app.route("/analyze_basic", methods=["GET"])
async def analyze_basic():
    """Google ADK SQL optimization endpoint."""
    sql = request.args.get("sql")
    if not sql or not sql.strip():
        return jsonify({"error": "SQL query cannot be empty!"}), 400

    try:
        # Use the agent from basic_agent.py
        runner = InMemoryRunner(adk_agent)

        # Create a session first
        session = await runner.session_service.create_session(
            app_name=runner.app_name, user_id="test_user"
        )

        # Run the optimization - InMemoryRunner.run returns generator of events
        events = []
        async for event in runner.run_async(
            user_id=session.user_id,
            session_id=session.id,
            new_message=types.Content(
                parts=[
                    types.Part(text=f"Please optimize this BigQuery SQL query:\n\n{sql.strip()}")
                ]
            ),
        ):
            events.append(event)

        # Extract final response from events
        result = events[-1].content if events else None

        # Google ADK with tools cannot use output_schema, so we get text response
        # Parse the JSON from the agent's response
        result_text = str(result)

        # Try to extract JSON from response (may be wrapped in markdown)
        try:
            if "```json" in result_text:
                json_start = result_text.find("```json") + 7
                json_end = result_text.find("```", json_start)
                result_text = result_text[json_start:json_end]
            elif "```" in result_text:
                json_start = result_text.find("```") + 3
                json_end = result_text.find("```", json_start)
                result_text = result_text[json_start:json_end]

            response_data = json.loads(result_text.strip())
        except json.JSONDecodeError:
            # Fallback
            response_data = {
                "antipatterns": [],
                "optimized_sql": None,
                "explanation": f"Failed to parse agent response as JSON: {result}",
            }

        return jsonify(response_data)

    except Exception as e:
        logger.exception(e)
        return jsonify({"error": str(e)}), 500


@app.route("/analyze_multi", methods=["GET"])
async def analyze_multi():
    """Google ADK hierarchical multi-agent SQL optimization endpoint."""
    sql = request.args.get("sql")
    if not sql or not sql.strip():
        return jsonify({"error": "SQL query cannot be empty!"}), 400

    try:
        logger.info(f"Starting multi-agent optimization for query: {sql[:100]}...")
        # Use ADK hierarchical multi-agent workflow
        result = await optimize_with_multi_agent(sql.strip(), credentials=credentials)
        logger.info(f"Multi-agent optimization completed. Result type: {type(result)}")

        # Result should be AgentResponse instance with output_schema from formatter agent
        if hasattr(result, "model_dump"):
            response_data = result.model_dump()
        elif isinstance(result, dict):
            response_data = result
        else:
            # Fallback
            response_data = {
                "antipatterns": [],
                "optimized_sql": None,
                "explanation": f"Unexpected response format: {result}",
            }

        return jsonify(response_data)

    except Exception as e:
        logger.exception(e)
        return jsonify({"error": str(e)}), 500


@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint."""
    return jsonify(
        {
            "status": "healthy",
            "agent_type": "google_adk",
            "endpoints": ["/analyze_basic", "/analyze_multi"],
        }
    )


async def shutdown(loop, signal=None):
    """Cleanup tasks tied to the application's shutdown."""
    if signal:
        logging.info(f"Received exit signal {signal.name}...")
    logging.info("Performing cleanup tasks...")
    logging.info("Asyncio event loop stopped")
    tasks = [t for t in asyncio.all_tasks(loop=loop) if t is not asyncio.current_task()]
    [task.cancel() for task in asyncio.as_completed(tasks)]
    await asyncio.gather(*tasks, return_exceptions=True)
    loop.stop()


async def main():
    loop = asyncio.get_running_loop()
    # Register signals to shutdown gracefully
    signals = (signal.SIGHUP, signal.SIGTERM, signal.SIGINT)
    for s in signals:
        loop.add_signal_handler(s, lambda s: asyncio.create_task(shutdown(loop, signal=s)))
    try:
        await app.run_task(debug=True, port=8881, host="0.0.0.0")
    finally:
        await shutdown(loop)


if __name__ == "__main__":
    asyncio.run(main())
