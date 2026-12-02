
import json
from statistics import mean, median

from tokenizer_utils import count_passage_tokens

from config import (
    CHUNK_MAX_TOKENS,
    MODEL_MAX_TOKENS
)


with open(
    "data/processed/chunks.json",
    encoding="utf-8"
) as file:

    chunks = json.load(file)


if not chunks:
    raise ValueError("Aucun chunk disponible")


counts = []
over_budget = []
over_model_limit = []


for chunk in chunks:

    tokens = count_passage_tokens(chunk["text"])

    counts.append(tokens)

    if tokens > CHUNK_MAX_TOKENS:
        over_budget.append(chunk)

    if tokens > MODEL_MAX_TOKENS:
        over_model_limit.append(chunk)


print("\n===== TOKEN ANALYSIS =====")

print("Total chunks :", len(chunks))
print("Tokens minimum :", min(counts))
print("Tokens maximum :", max(counts))
print("Tokens moyens :", round(mean(counts), 2))
print("Tokens mediane :", median(counts))

print(
    f"Chunks depassant {CHUNK_MAX_TOKENS} tokens :",
    len(over_budget)
)

print(
    f"Chunks depassant {MODEL_MAX_TOKENS} tokens :",
    len(over_model_limit)
)

for chunk in over_budget[:5]:

    print("\nSource :", chunk["source"])
    print("Page :", chunk["page"])
    print("Section :", chunk.get("section"))
    print("Tokens :", count_passage_tokens(chunk["text"]))
    print("Texte :", chunk["text"][:200])
