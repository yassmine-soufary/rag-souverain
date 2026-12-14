from sentence_transformers import SentenceTransformer

MODEL_NAME = "intfloat/multilingual-e5-small"

model = SentenceTransformer(MODEL_NAME)


def generate_embeddings(texts, is_query=False):

    prefix = "query: " if is_query else "passage: "

    inputs = [prefix + text for text in texts]

    vectors = model.encode(
        inputs,
        normalize_embeddings=True
    )

    return vectors.tolist()