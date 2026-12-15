
import json
from urllib.request import Request, urlopen

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen2.5:1.5b"


def generate_response(prompt):
    payload = json.dumps({
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False
    }).encode("utf-8")

    request = Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urlopen(request, timeout=120) as response:
        result = json.load(response)

    return result["response"]


if __name__ == "__main__":
    question = "Explique Docker et Kubernetes en français."
    answer = generate_response(question)
    print(answer)
