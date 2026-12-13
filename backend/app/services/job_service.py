from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.job_requirement import JobRequirement
from app.services.ai import embed_texts, extract_items


def ingest_job(db: Session, title: str, company: str, description: str) -> Job:
    items = extract_items("job description", description)
    vectors = embed_texts([item.text for item in items])

    job = Job(
        title=title,
        company=company,
        description=description,
        embedding=None,
    )
    db.add(job)
    db.flush()

    for item, vector in zip(items, vectors):
        db.add(
            JobRequirement(
                job_id=job.id,
                category=item.category,
                text=item.text,
                embedding=vector,
            )
        )

    db.commit()
    db.refresh(job)
    return job
