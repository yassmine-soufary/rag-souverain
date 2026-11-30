from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="RAG Souverain API")


class QueryRequest(BaseModel):
    question: str


@app.get("/")
def home():
    return {"message": "Bienvenue dans RAG Souverain API"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/query")
def query(request: QueryRequest):
    return {
        "question": request.question,
        "answer": "Réponse temporaire du backend"
    }