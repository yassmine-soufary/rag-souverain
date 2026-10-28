from fastapi import FastAPI

app = FastAPI(title="RAG Souverain API")


@app.get("/health")
def health():
    return {"status": "ok"}
