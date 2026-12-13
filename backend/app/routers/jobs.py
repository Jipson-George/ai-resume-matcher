from fastapi import APIRouter, Depends, HTTPException
from openai import OpenAIError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.job import Job
from app.models.job_requirement import JobRequirement
from app.services.job_service import ingest_job

router = APIRouter(tags=["jobs"])


class JobIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    company: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=20)


class RequirementOut(BaseModel):
    category: str
    text: str


class JobOut(BaseModel):
    job_id: int
    title: str
    company: str
    requirements: list[RequirementOut]


class JobSummary(BaseModel):
    job_id: int
    title: str
    company: str


@router.get("/jobs", response_model=list[JobSummary])
def list_jobs(db: Session = Depends(get_db)):
    jobs = db.query(Job).order_by(Job.id.desc()).all()
    return [
        JobSummary(job_id=job.id, title=job.title, company=job.company)
        for job in jobs
    ]


@router.post("/jobs", response_model=JobOut)
def create_job(payload: JobIn, db: Session = Depends(get_db)):
    try:
        job = ingest_job(
            db,
            title=payload.title.strip(),
            company=payload.company.strip(),
            description=payload.description.strip(),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OpenAIError as exc:
        raise HTTPException(status_code=502, detail=f"OpenAI request failed: {exc}") from exc

    requirements = (
        db.query(JobRequirement)
        .filter(JobRequirement.job_id == job.id)
        .order_by(JobRequirement.id)
        .all()
    )
    return JobOut(
        job_id=job.id,
        title=job.title,
        company=job.company,
        requirements=[
            RequirementOut(category=item.category, text=item.text)
            for item in requirements
        ],
    )
