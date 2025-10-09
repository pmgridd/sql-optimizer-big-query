import asyncio
import logging
from quart import Quart, request, jsonify
from src.openai_agents.basic_agent import optimize_query
from src.openai_agents.multi_agent import optimize_with_multi_agent
from src.common.env_setup import setup_aiplatform

# Setup credentials
credentials = setup_aiplatform()

app = Quart(__name__)
logger = logging.getLogger(__name__)

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)


@app.route("/analyze_basic", methods=["GET"])
async def analyze_basic():
    """OpenAI Agents basic SQL optimization endpoint.

    Query Parameters:
        sql: SQL query to optimize

    Returns:
        JSON with antipatterns, optimized_sql, and explanation
    """
    sql = request.args.get("sql")

    if not sql or not sql.strip():
        return jsonify({"error": "SQL query cannot be empty"}), 400

    try:
        logger.info(f"Received optimization request for query: {sql[:100]}...")

        response = await optimize_query(sql.strip())

        return jsonify(
            {
                "antipatterns": response.antipatterns,
                "optimized_sql": response.optimized_sql,
                "explanation": response.explanation,
            }
        )
    except Exception as e:
        logger.exception(f"Error optimizing query: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/analyze_multi", methods=["GET"])
async def analyze_multi():
    """OpenAI Agents multi-agent SQL optimization endpoint with parallel metadata collection.

    Query Parameters:
        sql: SQL query to optimize

    Returns:
        JSON with antipatterns, optimized_sql, and explanation
    """
    sql = request.args.get("sql")

    if not sql or not sql.strip():
        return jsonify({"error": "SQL query cannot be empty"}), 400

    try:
        logger.info(f"Received multi-agent optimization request for query: {sql[:100]}...")

        response = await optimize_with_multi_agent(sql.strip())

        return jsonify(
            {
                "antipatterns": response.antipatterns,
                "optimized_sql": response.optimized_sql,
                "explanation": response.explanation,
                "agent_type": "openai_multi_agent",
            }
        )
    except Exception as e:
        logger.exception(f"Error in multi-agent optimization: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint."""
    return jsonify(
        {
            "status": "healthy",
            "agent_type": "openai_agents",
            "endpoints": ["/analyze_basic", "/analyze_multi"],
        }
    )


async def main():
    """Run the Quart application."""
    logger.info("Starting OpenAI Agents SQL Optimizer web service on port 8882...")
    await app.run_task(debug=True, port=8882, host="0.0.0.0")


if __name__ == "__main__":
    asyncio.run(main())
