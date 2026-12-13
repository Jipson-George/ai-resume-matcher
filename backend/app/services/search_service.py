from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.candidate import Candidate
from app.models.job import Job
from app.models.job_requirement import JobRequirement
from app.models.resume import Resume
from app.models.resume_item import ResumeItem
from app.services.ai import embed_texts, evaluate_evidence
from app.services.search_log import logger

MIN_SIMILARITY = 0.40


def _similarity(distance: float) -> float:
    return round(max(0.0, 1 - float(distance)), 4)


def search_candidates(db: Session, query: str, limit: int) -> dict:
    logger.info("[search] query=%r limit=%s", query, limit)
    vector = embed_texts([query])[0]
    logger.info(
        "[search] query embedded into %s numbers. The page percentage is cosine similarity, not a model score.",
        len(vector),
    )
    distance = ResumeItem.embedding.cosine_distance(vector)
    rows = db.execute(
        select(ResumeItem, Candidate, distance.label("distance"))
        .join(Resume, ResumeItem.resume_id == Resume.id)
        .join(Candidate, Resume.candidate_id == Candidate.id)
        .order_by(distance)
        .limit(50)
    ).all()
    logger.info("[search] database returned %s closest lines (cap 50)", len(rows))
    logger.info("[search] similarity = max(0, 1 - cosine_distance). Lines under %.2f are dropped.", MIN_SIMILARITY)

    grouped: dict[int, dict] = {}
    kept_lines = 0
    for item, candidate, item_distance in rows:
        raw_distance = float(item_distance)
        similarity = _similarity(raw_distance)
        kept = similarity >= MIN_SIMILARITY
        logger.info(
            "[search] %s candidate=%s distance=%.4f similarity=%.4f (%s%%) | %s: %s",
            "KEEP" if kept else "DROP",
            candidate.name,
            raw_distance,
            similarity,
            round(similarity * 100),
            item.category,
            item.text[:140],
        )
        if not kept:
            continue
        kept_lines += 1
        bucket = grouped.setdefault(
            candidate.id,
            {
                "candidate_id": candidate.id,
                "name": candidate.name,
                "email": candidate.email,
                "similarity": 0.0,
                "evidence": [],
            },
        )
        bucket["similarity"] = max(bucket["similarity"], similarity)
        bucket["evidence"].append(
            {
                "category": item.category,
                "text": item.text,
                "similarity": similarity,
            }
        )

    results = sorted(grouped.values(), key=lambda row: row["similarity"], reverse=True)
    trimmed = []
    for result in results[:limit]:
        result["evidence"] = sorted(
            result["evidence"],
            key=lambda row: row["similarity"],
            reverse=True,
        )[:5]
        trimmed.append(result)
        logger.info(
            "[search] shortlist %s best_similarity=%.4f (%s%%) lines_sent_to_model=%s",
            result["name"],
            result["similarity"],
            round(result["similarity"] * 100),
            len(result["evidence"]),
        )
    if not trimmed:
        logger.info("[search] no line cleared %.2f, so the model is not called", MIN_SIMILARITY)
    logger.info("[search] cosine percentages are final. The model reads the kept lines and does not change them.")
    return {
        "results": trimmed,
        "compared": len(rows),
        "kept_lines": kept_lines,
    }


def search_jobs_for_candidate(db: Session, candidate_id: int, limit: int) -> list[dict]:
    candidate = db.get(Candidate, candidate_id)
    if candidate is None:
        raise ValueError("Candidate not found.")

    items = db.scalars(
        select(ResumeItem)
        .join(Resume, ResumeItem.resume_id == Resume.id)
        .where(Resume.candidate_id == candidate_id)
    ).all()
    if not items:
        raise ValueError("This candidate has no extracted evidence yet.")

    profile = "\n".join(f"{item.category}: {item.text}" for item in items)[:12000]
    vector = embed_texts([profile])[0]
    distance = JobRequirement.embedding.cosine_distance(vector)
    rows = db.execute(
        select(JobRequirement, Job, distance.label("distance"))
        .join(Job, JobRequirement.job_id == Job.id)
        .order_by(distance)
        .limit(50)
    ).all()

    grouped: dict[int, dict] = {}
    for requirement, job, item_distance in rows:
        similarity = _similarity(item_distance)
        if similarity < MIN_SIMILARITY:
            continue
        bucket = grouped.setdefault(
            job.id,
            {
                "job_id": job.id,
                "title": job.title,
                "company": job.company,
                "similarity": 0.0,
                "evidence": [],
            },
        )
        bucket["similarity"] = max(bucket["similarity"], similarity)
        bucket["evidence"].append(
            {
                "category": requirement.category,
                "text": requirement.text,
                "similarity": similarity,
            }
        )

    results = sorted(grouped.values(), key=lambda row: row["similarity"], reverse=True)
    for result in results[:limit]:
        result["evidence"] = sorted(
            result["evidence"],
            key=lambda row: row["similarity"],
            reverse=True,
        )[:5]
    return results[:limit]


def evaluate_candidate_for_job(db: Session, candidate_id: int, job_id: int) -> dict:
    candidate = db.get(Candidate, candidate_id)
    job = db.get(Job, job_id)
    if candidate is None or job is None:
        raise ValueError("Candidate or job not found.")

    requirements = db.scalars(
        select(JobRequirement).where(JobRequirement.job_id == job_id)
    ).all()
    if not requirements:
        raise ValueError("This job has no extracted requirements yet.")

    pairs = []
    for requirement in requirements:
        distance = ResumeItem.embedding.cosine_distance(requirement.embedding)
        rows = db.execute(
            select(ResumeItem, distance.label("distance"))
            .join(Resume, ResumeItem.resume_id == Resume.id)
            .where(Resume.candidate_id == candidate_id)
            .order_by(distance)
            .limit(3)
        ).all()
        evidence = [
            {
                "category": item.category,
                "text": item.text,
                "similarity": _similarity(item_distance),
            }
            for item, item_distance in rows
        ]
        pairs.append(
            {
                "requirement": requirement.text,
                "category": requirement.category,
                "evidence": evidence,
            }
        )

    if not any(pair["evidence"] for pair in pairs):
        raise ValueError("This candidate has no extracted evidence yet.")

    assessment = evaluate_evidence(job.title, pairs)
    return {
        "candidate_id": candidate.id,
        "candidate_name": candidate.name,
        "job_id": job.id,
        "job_title": job.title,
        "overall_score": assessment.overall_score,
        "explanation": assessment.explanation,
        "supported": assessment.supported,
        "unsupported": assessment.unsupported,
        "retrieved": pairs,
        "note": (
            "This score is an evidence assessment from the language model. "
            "It is not the vector similarity used to retrieve evidence."
        ),
    }
