import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from openai import OpenAIError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import SessionLocal, get_db
from app.models.candidate import Candidate
from app.services.ai import score_matches
from app.services.search_service import (
    evaluate_candidate_for_job,
    search_candidates,
    search_jobs_for_candidate,
)

router = APIRouter(tags=["search"])


class CandidateSummary(BaseModel):
    candidate_id: int
    name: str
    email: str


class EvidenceOut(BaseModel):
    category: str
    text: str
    similarity: float


class CandidateMatch(BaseModel):
    candidate_id: int
    name: str
    email: str
    similarity: float
    supports_query: bool
    reason: str
    evidence: list[EvidenceOut]


class CandidateSearchIn(BaseModel):
    query: str = Field(min_length=3)
    limit: int = Field(default=5, ge=1, le=20)


class CandidateSearchOut(BaseModel):
    query: str
    results: list[CandidateMatch]
    note: str


class JobMatch(BaseModel):
    job_id: int
    title: str
    company: str
    similarity: float
    evidence: list[EvidenceOut]


class JobSearchIn(BaseModel):
    candidate_id: int
    limit: int = Field(default=5, ge=1, le=20)


class JobSearchOut(BaseModel):
    candidate_id: int
    results: list[JobMatch]
    note: str


class EvaluationIn(BaseModel):
    candidate_id: int
    job_id: int


@router.get("/candidates", response_model=list[CandidateSummary])
def list_candidates(db: Session = Depends(get_db)):
    candidates = db.query(Candidate).order_by(Candidate.name).all()
    return [
        CandidateSummary(candidate_id=candidate.id, name=candidate.name, email=candidate.email)
        for candidate in candidates
    ]


@router.post("/search/candidates", response_model=CandidateSearchOut)
async def find_candidates(payload: CandidateSearchIn, db: Session = Depends(get_db)):
    query = payload.query.strip()
    try:
        found = search_candidates(db, query, payload.limit)
        results = await score_matches(query, found["results"])
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OpenAIError as exc:
        raise HTTPException(status_code=502, detail=f"OpenAI request failed: {exc}") from exc

    return CandidateSearchOut(
        query=query,
        results=results,
        note=(
            "Lines under 40% similarity are hidden. "
            "Each remaining person is read separately, and those readings run at the same time. "
            "A reading says whether that person's lines support the query. "
            "It is not a hiring decision."
        ),
    )


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/search/candidates/stream")
async def stream_candidates(payload: CandidateSearchIn):
    query = payload.query.strip()
    note = (
        "Lines under 40% similarity are hidden. "
        "Each remaining person is read separately, and those readings run at the same time. "
        "A reading says whether that person's lines support the query. "
        "It is not a hiring decision."
    )

    async def events():
        yield _sse("progress", {"message": "Turning the query into numbers."})
        db = SessionLocal()
        try:
            try:
                found = search_candidates(db, query, payload.limit)
            except RuntimeError as exc:
                yield _sse("error", {"detail": str(exc)})
                return
            except OpenAIError as exc:
                yield _sse("error", {"detail": f"OpenAI request failed: {exc}"})
                return
        finally:
            db.close()

        results = found["results"]
        if results:
            names = ", ".join(item["name"] for item in results)
            yield _sse(
                "progress",
                {
                    "message": (
                        f"Compared {found['compared']} lines. "
                        f"{found['kept_lines']} stayed above 40% for {names}."
                    )
                },
            )
        else:
            yield _sse(
                "progress",
                {"message": f"Compared {found['compared']} lines. None were close enough."},
            )

        queue: asyncio.Queue = asyncio.Queue()

        async def on_event(event: dict) -> None:
            await queue.put(event)

        async def score() -> None:
            try:
                scored = await score_matches(query, results, on_event)
                body = CandidateSearchOut(query=query, results=scored, note=note).model_dump()
                await queue.put({"_result": body})
            except RuntimeError as exc:
                await queue.put({"_error": str(exc)})
            except OpenAIError as exc:
                await queue.put({"_error": f"OpenAI request failed: {exc}"})
            finally:
                await queue.put(None)

        task = asyncio.create_task(score())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                if "_error" in item:
                    yield _sse("error", {"detail": item["_error"]})
                    break
                if "_result" in item:
                    yield _sse("result", item["_result"])
                    break
                yield _sse("progress", item)
        finally:
            await task

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/search/jobs", response_model=JobSearchOut)
def find_jobs(payload: JobSearchIn, db: Session = Depends(get_db)):
    try:
        results = search_jobs_for_candidate(db, payload.candidate_id, payload.limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OpenAIError as exc:
        raise HTTPException(status_code=502, detail=f"OpenAI request failed: {exc}") from exc

    return JobSearchOut(
        candidate_id=payload.candidate_id,
        results=results,
        note=(
            "Requirements under 40% similarity are hidden. "
            "Similarity is vector closeness, not a qualification score."
        ),
    )


@router.post("/evaluate")
def evaluate(payload: EvaluationIn, db: Session = Depends(get_db)):
    try:
        return evaluate_candidate_for_job(db, payload.candidate_id, payload.job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OpenAIError as exc:
        raise HTTPException(status_code=502, detail=f"OpenAI request failed: {exc}") from exc
