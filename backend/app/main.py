from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware

from app.schemas import QueryRequest, QueryResponse, HealthResponse
from app.routers import documents, auth
from app.security import get_current_user

app = FastAPI(title="RAG Souverain API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)

app.include_router(
    documents.router,
    dependencies=[Depends(get_current_user)]
)


@app.get("/")
def home():
    return {"message": "Bienvenue dans RAG Souverain API"}


@app.get("/health", response_model=HealthResponse)
def health():
    return {"status": "ok"}


@app.post("/query", response_model=QueryResponse)
def query(
    request: QueryRequest,
    username: str = Depends(get_current_user)
):
    return {
        "question": request.question,
        "answer": "Réponse temporaire du backend"
    }