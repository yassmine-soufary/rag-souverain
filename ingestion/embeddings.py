
from sentence_transformers import SentenceTransformer

model = SentenceTransformer("intfloat/multilingual-e5-small")

def generate_embeddings(texts, is_query=False):
    prefix = "query: " if is_query else "passage: "
    inputs = [prefix + text for text in texts]

    return model.encode(
        inputs,
        normalize_embeddings=True
    ).tolist()


if __name__ == "__main__":
    documents = [
        "Docker permet d'exécuter des conteneurs.",
        "Kubernetes orchestre des conteneurs.",
        "MinIO est un système de stockage objet."
    ]

    vectors = generate_embeddings(documents)

    print("Nombre de vecteurs :", len(vectors))
    print("Dimension :", len(vectors[0]))
