from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware

from app.schemas import HealthResponse
from app.routers import documents, auth, rag, deletion, access, preview
from app.security import get_current_user


app = FastAPI(
    title="RAG Souverain API",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


app.include_router(auth.router)

app.include_router(
    documents.router,
    dependencies=[Depends(get_current_user)]
)

app.include_router(rag.router)

app.include_router(deletion.router)
app.include_router(access.router)
app.include_router(preview.router)

from app.routers import history
app.include_router(history.router)


@app.get("/")
def home():
    return {
        "message": "Bienvenue dans RAG Souverain API"
    }


@app.get("/health", response_model=HealthResponse)
def health():
    return {
        "status": "ok"
    }
