from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from openai import OpenAIError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.resume_item import ResumeItem
from app.services.resume_service import ingest_resume

router = APIRouter(prefix="/resumes", tags=["resumes"])


class ResumeItemOut(BaseModel):
    category: str
    text: str


class ResumeOut(BaseModel):
    resume_id: int
    candidate_id: int
    name: str
    email: str
    filename: str | None
    items: list[ResumeItemOut]


@router.post("", response_model=ResumeOut)
async def upload_resume(
    name: str = Form(...),
    email: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    cleaned_name = " ".join(name.split())
    cleaned_email = email.strip().lower()
    if not cleaned_name or "@" not in cleaned_email:
        raise HTTPException(status_code=400, detail="Enter a name and a valid email.")

    filename = file.filename or "resume"
    extension = filename.lower().rsplit(".", 1)[-1]
    if extension not in {"pdf", "docx"}:
        raise HTTPException(status_code=400, detail="Upload a PDF or DOCX resume.")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(file_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Resume files must be 5 MB or smaller.")

    try:
        resume = ingest_resume(db, cleaned_name, cleaned_email, filename, file_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OpenAIError as exc:
        raise HTTPException(status_code=502, detail=f"OpenAI request failed: {exc}") from exc

    items = (
        db.query(ResumeItem)
        .filter(ResumeItem.resume_id == resume.id)
        .order_by(ResumeItem.id)
        .all()
    )
    return ResumeOut(
        resume_id=resume.id,
        candidate_id=resume.candidate_id,
        name=resume.candidate.name,
        email=resume.candidate.email,
        filename=resume.file_path,
        items=[ResumeItemOut(category=item.category, text=item.text) for item in items],
    )
