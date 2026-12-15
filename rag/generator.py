
import requests

from rag.config import (
    OLLAMA_URL,
    LLM_MODEL,
    OLLAMA_TIMEOUT,
    LLM_TEMPERATURE,
    LLM_NUM_CTX,
    LLM_NUM_PREDICT
)


class GenerationError(RuntimeError):
    """
    Base exception for LLM generation errors.
    """
    pass


class OllamaUnavailableError(GenerationError):
    """
    Raised when Ollama cannot be reached.
    """
    pass


class OllamaTimeoutError(GenerationError):
    """
    Raised when Ollama exceeds the request timeout.
    """
    pass


class InvalidOllamaResponseError(GenerationError):
    """
    Raised when Ollama returns an invalid response.
    """
    pass


def generate_response(prompt, *, output_schema=None):
    """
    Generate a response using the local Ollama API.

    Args:
        prompt: Complete prompt sent to the LLM.

    Returns:
        Generated response as a non-empty string.

    Raises:
        ValueError: Invalid prompt.
        GenerationError: Ollama generation failure.
    """

    # Validate prompt
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt must not be empty")

    prompt = prompt.strip()

    # Build Ollama request
    payload = {
        "model": LLM_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": LLM_TEMPERATURE,
            "num_ctx": LLM_NUM_CTX,
            "num_predict": LLM_NUM_PREDICT
        }
    }

    if output_schema is not None:
        payload["format"] = output_schema

    # Send request to Ollama
    try:

        response = requests.post(
            OLLAMA_URL,
            json=payload,
            timeout=OLLAMA_TIMEOUT
        )

        response.raise_for_status()

    except requests.exceptions.Timeout as exc:

        raise OllamaTimeoutError(
            "Ollama generation request timed out"
        ) from exc

    except requests.exceptions.ConnectionError as exc:

        raise OllamaUnavailableError(
            "Unable to connect to Ollama"
        ) from exc

    except requests.exceptions.HTTPError as exc:

        raise GenerationError(
            f"Ollama HTTP error: {response.status_code}"
        ) from exc

    except requests.exceptions.RequestException as exc:

        raise GenerationError(
            "Ollama request failed"
        ) from exc

    # Parse JSON response
    try:

        result = response.json()

    except ValueError as exc:

        raise InvalidOllamaResponseError(
            "Ollama returned invalid JSON"
        ) from exc

    # Validate response structure
    if not isinstance(result, dict):

        raise InvalidOllamaResponseError(
            "Ollama response must be a JSON object"
        )

    # Detect Ollama API errors
    if result.get("error"):

        raise GenerationError(
            "Ollama reported a generation error"
        )

    # Validate generation completion
    if result.get("done") is not True:

        raise InvalidOllamaResponseError(
            "Ollama generation is incomplete"
        )

    if output_schema is not None and result.get("done_reason") == "length":
        raise InvalidOllamaResponseError("Truncated structured response")

    # Extract generated answer
    answer = result.get("response")

    if not isinstance(answer, str) or not answer.strip():

        raise InvalidOllamaResponseError(
            "Ollama returned an empty or invalid answer"
        )

    return answer.strip()
