import json
import logging
import os

from dotenv import load_dotenv
from google.cloud import aiplatform
from smolagents import LiteLLMModel
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

logging.basicConfig(
    format=f"%(asctime)s: %(levelname)s - %(message)s",
    level=logging.DEBUG,
    datefmt="%m/%d/%Y %H:%M:%S",
)

logger = logging.getLogger(__name__)


def create_llm(model_name="gemini-2.0-flash", temperature=1.0, callbacks=None):
    """
    Creates a Langchain ChatGoogleGenerativeAI LLM.

    Args:
        model_name (str): The name of the Google Gemini model to use.
        temperature (float): The temperature setting for the model.

    Returns:
        ChatGoogleGenerativeAI: A Langchain ChatGoogleGenerativeAI LLM.
    """
    llm = ChatGoogleGenerativeAI(model=model_name, temperature=temperature, callbacks=callbacks)
    return llm


def create_llm_smolagent(model_name: str = "gemini-2.0-flash", temperature: float = 1.0, callbacks=None) -> LiteLLMModel:
    """
    Creates a LiteLLMModel for use with SmolAgent/Gemini.

    Args:
        model_name (str): The name of the Google Gemini model to use.
        temperature (float): The temperature setting for the model.
        callbacks (list, optional): List of callback functions for streaming or logging.

    Returns:
        LiteLLMModel: A SmolAgent-compatible LLM instance.
    """
    llm = LiteLLMModel(model_name=model_name, temperature=temperature, callbacks=callbacks)
    return llm
