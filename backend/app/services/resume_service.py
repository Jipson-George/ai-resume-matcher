from sqlalchemy.orm import Session

from app.models.candidate import Candidate
from app.models.resume import Resume
from app.models.resume_item import ResumeItem
from app.services.ai import embed_texts, extract_items
from app.utilis.file_extractor import extract_text


def ingest_resume(
    db: Session,
    name: str,
    email: str,
    filename: str,
    file_bytes: bytes,
) -> Resume:
    source_text = extract_text(file_bytes, filename)
    if not source_text:
        raise ValueError("No text could be read from this file.")

    items = extract_items("resume", source_text)
    vectors = embed_texts([item.text for item in items])

    candidate = db.query(Candidate).filter(Candidate.email == email).one_or_none()
    if candidate is None:
        candidate = Candidate(name=name, email=email)
        db.add(candidate)
        db.flush()
    else:
        candidate.name = name

    resume = Resume(
        candidate=candidate,
        file_path=filename,
        parsed_content=source_text,
        parsed_data={"items": [item.model_dump() for item in items]},
        embedding=None,
    )
    db.add(resume)
    db.flush()

    for item, vector in zip(items, vectors):
        db.add(
            ResumeItem(
                resume_id=resume.id,
                category=item.category,
                text=item.text,
                embedding=vector,
            )
        )

    db.commit()
    db.refresh(resume)
    return resume
