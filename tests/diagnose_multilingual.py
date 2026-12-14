
import sys
import json

from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT_DIR))

from rag.retriever import retrieve_chunks


EXPECTED_CHUNK = (
    "051861f7-5425-509d-9e8d-7c63c1dc8a85"
)


with open(
    ROOT_DIR / "data" / "processed" / "chunks.json",
    encoding="utf-8"
) as file:

    chunks = json.load(file)


document_ids = list(dict.fromkeys(
    chunk["document_id"]
    for chunk in chunks
))


questions = {
    "French": (
        "Quelle est la difference entre "
        "un Pod Kubernetes et un conteneur Docker ?"
    ),

    "English": (
        "What is the difference between "
        "a Kubernetes Pod and a Docker container?"
    ),

    "Arabic original": (
        "ما الفرق بين البود والحاوية في كوبيرنيتس؟"
    ),

    "Arabic with technical terms": (
        "ما الفرق بين Pod في Kubernetes "
        "و Container في Docker؟"
    ),

    "Arabic alternative": (
        "ما الفرق بين وحدة التشغيل والحاوية "
        "في Kubernetes؟"
    ),

    "Unrelated question": (
        "Quelle est la recette du couscous marocain ?"
    )
}


for label, question in questions.items():

    print("\n" + "=" * 65)

    print("TEST:", label)
    print("QUESTION:", question)

    results = retrieve_chunks(
        question=question,
        document_ids=document_ids,
        top_k=50
    )

    print("Results:", len(results))

    expected_rank = None
    expected_score = None

    for rank, result in enumerate(
        results,
        start=1
    ):

        if rank <= 5:

            print(
                f"Rank {rank} | "
                f"Score: {result['score']:.4f} | "
                f"Page: {result['page']} | "
                f"Section: {result['section']}"
            )

        if result["chunk_id"] == EXPECTED_CHUNK:

            expected_rank = rank
            expected_score = result["score"]

    print("Expected chunk rank:", expected_rank)
    print("Expected chunk score:", expected_score)

    if expected_rank is not None and expected_rank <= 5:

        print("EXPECTED CHUNK FOUND IN TOP 5")

    else:

        print("EXPECTED CHUNK NOT IN TOP 5")


print("\nMULTILINGUAL DIAGNOSTIC COMPLETED")
