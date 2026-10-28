# RAG Souverain
## Project Overview

RAG Souverain is a project focused on building a Retrieval-Augmented Generation (RAG) system using open-source AI models and self-hosted infrastructure.

## phase1— FastAPI Backend Setup

### Objectives
Set up the initial backend environment for API development.

### Completed Tasks
- Created a Python virtual environment for backend development.
- Installed FastAPI and Uvicorn.
- Created the initial FastAPI application in `app/main.py`.
- Configured the API title as `RAG Souverain API`.
- Implemented a `/health` endpoint to check API availability.
- Ran the API locally and verified that the endpoint returns:

```json
{
  "status": "ok"
}
```

### Files Created
- `app/main.py` — initial FastAPI application and health endpoint.
- `requirements.txt` — backend dependencies.

### Next Steps
- Integrate the backend files into the project repository.
- Define API routes for document ingestion and RAG queries.
- Prepare integration with the AI/RAG module.
- Add automated tests.
- Prepare Docker deployment.
