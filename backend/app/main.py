from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
app = FastAPI(
    title="AI Resume Matcher",
    description="AI-powered resume and job matching API",
    version="1.0.0"
)

# Allow our Vue frontend to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "message": "AI Resume Matcher API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "AI Resume Matcher"
    }
@app.get("/db-health")
def database_health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))

    return {
        "status": "connected",
        "database": "PostgreSQL"
    }