from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.routers.jobs import router as jobs_router
from app.routers.resume import router as resume_router
from app.routers.search import router as search_router

app = FastAPI(
    title="Semantic Job and Candidate Search",
    description="Retrieve candidates and jobs by the meaning of the evidence, then optionally evaluate that evidence.",
    version="1.0.0"
)

# Allow our Vue frontend to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "message": "Semantic Job and Candidate Search API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "Semantic Job and Candidate Search"
    }
@app.get("/db-health")
def database_health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))

    return {
        "status": "connected",
        "database": "PostgreSQL"
    }


app.include_router(resume_router)
app.include_router(jobs_router)
app.include_router(search_router)


@app.exception_handler(OperationalError)
def database_unavailable(request: Request, exc: OperationalError):
    return JSONResponse(
        status_code=503,
        content={
            "detail": "PostgreSQL is not reachable. Start it with docker compose up -d, then run alembic upgrade head from backend."
        },
    )