
import sys

from pathlib import Path
from unittest.mock import Mock, patch

import requests


ROOT_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT_DIR))


from rag.generator import (
    generate_response,
    GenerationError,
    OllamaUnavailableError,
    OllamaTimeoutError,
    InvalidOllamaResponseError
)

from rag.config import (
    OLLAMA_URL,
    LLM_MODEL,
    OLLAMA_TIMEOUT,
    LLM_TEMPERATURE,
    LLM_NUM_CTX,
    LLM_NUM_PREDICT
)


def mock_response(data):

    response = Mock()

    response.status_code = 200

    response.json.return_value = data

    return response


def expect_exception(exception_type, function):

    try:

        function()

    except exception_type:

        return

    raise AssertionError(
        f"Expected {exception_type.__name__}"
    )


def test_successful_generation():

    response = mock_response({
        "response": "  Docker uses containers.  ",
        "done": True
    })

    with patch(
        "rag.generator.requests.post",
        return_value=response
    ) as mocked_post:

        result = generate_response("Explain Docker")

        assert result == "Docker uses containers."

        mocked_post.assert_called_once()

        response.raise_for_status.assert_called_once()

    print("TEST PASSED: successful generation")


def test_request_configuration():

    response = mock_response({
        "response": "Test answer",
        "done": True
    })

    with patch(
        "rag.generator.requests.post",
        return_value=response
    ) as mocked_post:

        generate_response("Test prompt")

        mocked_post.assert_called_once_with(
            OLLAMA_URL,
            json={
                "model": LLM_MODEL,
                "prompt": "Test prompt",
                "stream": False,
                "options": {
                    "temperature": LLM_TEMPERATURE,
                    "num_ctx": LLM_NUM_CTX,
                    "num_predict": LLM_NUM_PREDICT
                }
            },
            timeout=OLLAMA_TIMEOUT
        )

    print("TEST PASSED: request configuration")


def test_invalid_prompt():

    with patch(
        "rag.generator.requests.post"
    ) as mocked_post:

        for prompt in ["", "   ", None, 123]:

            expect_exception(
                ValueError,
                lambda: generate_response(prompt)
            )

        mocked_post.assert_not_called()

    print("TEST PASSED: invalid prompt validation")


def test_connection_error():

    with patch(
        "rag.generator.requests.post",
        side_effect=requests.exceptions.ConnectionError(
            "Ollama unavailable"
        )
    ):

        expect_exception(
            OllamaUnavailableError,
            lambda: generate_response("Test prompt")
        )

    print("TEST PASSED: Ollama unavailable")


def test_timeout():

    with patch(
        "rag.generator.requests.post",
        side_effect=requests.exceptions.Timeout(
            "Request timed out"
        )
    ):

        expect_exception(
            OllamaTimeoutError,
            lambda: generate_response("Test prompt")
        )

    print("TEST PASSED: Ollama timeout")


def test_http_error():

    response = mock_response({})

    response.status_code = 500

    response.raise_for_status.side_effect = (
        requests.exceptions.HTTPError(
            "Internal server error"
        )
    )

    with patch(
        "rag.generator.requests.post",
        return_value=response
    ):

        expect_exception(
            GenerationError,
            lambda: generate_response("Test prompt")
        )

    print("TEST PASSED: HTTP error handling")


def test_generic_request_error():

    with patch(
        "rag.generator.requests.post",
        side_effect=requests.exceptions.RequestException(
            "Unexpected request failure"
        )
    ):

        expect_exception(
            GenerationError,
            lambda: generate_response("Test prompt")
        )

    print("TEST PASSED: generic request error")


def test_invalid_json():

    response = mock_response({})

    response.json.side_effect = ValueError(
        "Invalid JSON"
    )

    with patch(
        "rag.generator.requests.post",
        return_value=response
    ):

        expect_exception(
            InvalidOllamaResponseError,
            lambda: generate_response("Test prompt")
        )

    print("TEST PASSED: invalid JSON")


def test_invalid_response_structure():

    for data in [None, [], "invalid", 123]:

        response = mock_response(data)

        with patch(
            "rag.generator.requests.post",
            return_value=response
        ):

            expect_exception(
                InvalidOllamaResponseError,
                lambda: generate_response("Test prompt")
            )

    print("TEST PASSED: invalid response structure")


def test_ollama_api_error():

    response = mock_response({
        "error": "Model not found"
    })

    with patch(
        "rag.generator.requests.post",
        return_value=response
    ):

        expect_exception(
            GenerationError,
            lambda: generate_response("Test prompt")
        )

    print("TEST PASSED: Ollama API error")


def test_incomplete_generation():

    for data in [
        {
            "response": "Partial answer",
            "done": False
        },
        {
            "response": "Partial answer"
        }
    ]:

        response = mock_response(data)

        with patch(
            "rag.generator.requests.post",
            return_value=response
        ):

            expect_exception(
                InvalidOllamaResponseError,
                lambda: generate_response("Test prompt")
            )

    print("TEST PASSED: incomplete generation")


def test_empty_or_invalid_answer():

    for answer in ["", "   ", None, 123]:

        response = mock_response({
            "response": answer,
            "done": True
        })

        with patch(
            "rag.generator.requests.post",
            return_value=response
        ):

            expect_exception(
                InvalidOllamaResponseError,
                lambda: generate_response("Test prompt")
            )

    print("TEST PASSED: empty or invalid answer")


def test_multilingual_response_preserved():

    answers = [
        "Docker utilise des conteneurs.",
        "Docker uses containers.",
        "يستخدم Docker الحاويات."
    ]

    for answer in answers:

        response = mock_response({
            "response": answer,
            "done": True
        })

        with patch(
            "rag.generator.requests.post",
            return_value=response
        ):

            result = generate_response("Test prompt")

            assert result == answer

    print("TEST PASSED: multilingual response preservation")


if __name__ == "__main__":

    test_successful_generation()
    test_request_configuration()
    test_invalid_prompt()
    test_connection_error()
    test_timeout()
    test_http_error()
    test_generic_request_error()
    test_invalid_json()
    test_invalid_response_structure()
    test_ollama_api_error()
    test_incomplete_generation()
    test_empty_or_invalid_answer()
    test_multilingual_response_preserved()

    print("\nALL GENERATOR TESTS PASSED")
