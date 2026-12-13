import asyncio
import json

from openai import AsyncOpenAI, OpenAI, OpenAIError
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.services.search_log import logger


class ExtractedItem(BaseModel):
    category: str
    text: str


class ExtractionPayload(BaseModel):
    items: list[ExtractedItem]


class EvaluationPayload(BaseModel):
    overall_score: int
    explanation: str
    supported: list[dict]
    unsupported: list[dict]


class QueryJudgment(BaseModel):
    candidate_id: int
    supports: bool
    reason: str


class OneQueryJudgment(BaseModel):
    supports: bool
    reason: str


def _require_api_key() -> str:
    if not settings.OPENAI_API_KEY:
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Add it to backend/.env and restart the API."
        )
    return settings.OPENAI_API_KEY


def get_client() -> OpenAI:
    return OpenAI(api_key=_require_api_key())


def get_async_client() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=_require_api_key())


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    trimmed = [text[:8000] for text in texts]
    response = get_client().embeddings.create(
        model=settings.EMBEDDING_MODEL,
        input=trimmed,
    )
    ordered = sorted(response.data, key=lambda item: item.index)
    return [item.embedding for item in ordered]


def extract_items(document_kind: str, source_text: str) -> list[ExtractedItem]:
    instructions = (
        "Extract concrete evidence from the source. "
        "Each item is one short statement that appears in the source or is a close paraphrase of it. "
        "Do not invent experience, skills, or requirements. "
        "Use a short category such as skill, responsibility, experience, qualification, "
        "tool, domain, education, or certification. "
        "Choose a different clear category when the profession needs one. "
        "This must work for any profession, not only software. "
        'Return JSON: {"items": [{"category": "skill", "text": "..."}]}'
    )
    response = get_client().chat.completions.create(
        model=settings.CHAT_MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": instructions},
            {
                "role": "user",
                "content": f"{document_kind}:\n\n{source_text[:20000]}",
            },
        ],
    )
    raw = response.choices[0].message.content or "{}"
    try:
        payload = ExtractionPayload.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise RuntimeError("The model did not return usable extracted items.") from exc

    items: list[ExtractedItem] = []
    for item in payload.items:
        text = " ".join(item.text.split())
        category = " ".join(item.category.split())[:80]
        if text and category:
            items.append(ExtractedItem(category=category, text=text[:2000]))
        if len(items) == 40:
            break

    if not items:
        raise RuntimeError("No evidence could be extracted from this document.")
    return items


_JUDGE_INSTRUCTIONS = (
    "You decide whether retrieved resume lines support a search query. "
    "Use only the lines given for this one person. "
    "supports is true only when those lines show the query is met. "
    "Quote the line you relied on inside reason. "
    "If the lines are about a different role or skill, supports is false. "
    "This is an evidence reading, not a hiring decision. "
    'Return JSON: {"supports": false, "reason": "..."}'
)


def _unassessed(candidate_id: int) -> QueryJudgment:
    return QueryJudgment(
        candidate_id=candidate_id,
        supports=False,
        reason="The model did not assess these lines.",
    )


async def _score_one(client: AsyncOpenAI, query: str, match: dict) -> QueryJudgment:
    candidate_id = match["candidate_id"]
    logger.info(
        "[search] model start name=%s candidate_id=%s lines=%s cosine_similarity=%.4f",
        match["name"],
        candidate_id,
        len(match["evidence"]),
        match["similarity"],
    )
    try:
        response = await client.chat.completions.create(
            model=settings.CHAT_MODEL,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _JUDGE_INSTRUCTIONS},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "query": query,
                            "name": match["name"],
                            "evidence": [item["text"] for item in match["evidence"]],
                        }
                    ),
                },
            ],
        )
        raw = response.choices[0].message.content or "{}"
        payload = OneQueryJudgment.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError, OpenAIError) as exc:
        logger.info(
            "[search] model failed name=%s candidate_id=%s error=%s",
            match["name"],
            candidate_id,
            exc,
        )
        return _unassessed(candidate_id)

    reason = " ".join(payload.reason.split())[:400]
    logger.info(
        "[search] model done name=%s supports=%s reason=%s",
        match["name"],
        payload.supports,
        reason or "No reason was given.",
    )
    return QueryJudgment(
        candidate_id=candidate_id,
        supports=payload.supports,
        reason=reason or "No reason was given.",
    )


async def score_matches(query: str, matches: list[dict], on_event=None) -> list[dict]:
    if not matches:
        logger.info("[search] model skipped because the shortlist is empty")
        return []

    logger.info("[search] scoring %s people in parallel", len(matches))

    client = get_async_client()
    semaphore = asyncio.Semaphore(5)

    async def limited(match: dict) -> QueryJudgment:
        async with semaphore:
            if on_event is not None:
                await on_event({"message": f"Reading {match['name']}."})
            judgment = await _score_one(client, query, match)
            if on_event is not None:
                verdict = "supports the query" if judgment.supports else "does not support the query"
                await on_event({"message": f"{match['name']} {verdict}."})
            return judgment

    judgments = await asyncio.gather(*(limited(match) for match in matches))
    by_id = {item.candidate_id: item for item in judgments}
    for match in matches:
        judgment = by_id[match["candidate_id"]]
        match["supports_query"] = judgment.supports
        match["reason"] = judgment.reason
        logger.info(
            "[search] page will show %s at %s%% cosine similarity. Model supports=%s. The percentage was not replaced.",
            match["name"],
            round(match["similarity"] * 100),
            judgment.supports,
        )
    matches.sort(key=lambda row: (row["supports_query"], row["similarity"]), reverse=True)
    return matches


def evaluate_evidence(job_title: str, pairs: list[dict]) -> EvaluationPayload:
    instructions = (
        "You assess whether retrieved resume evidence supports each job requirement. "
        "Use only the evidence provided. "
        "A requirement with no supporting evidence means the profile does not show it, "
        "not that the person lacks the ability. "
        "overall_score is an evidence assessment from 0 to 100. "
        "It is not a vector similarity score and not a hiring decision. "
        "Return JSON with overall_score, explanation, supported, and unsupported. "
        "supported items have requirement, evidence (list of strings), and reason. "
        "unsupported items have requirement and reason."
    )
    response = get_client().chat.completions.create(
        model=settings.CHAT_MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": instructions},
            {
                "role": "user",
                "content": json.dumps({"job_title": job_title, "requirements": pairs}),
            },
        ],
    )
    raw = response.choices[0].message.content or "{}"
    try:
        payload = EvaluationPayload.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise RuntimeError("The model did not return a usable evaluation.") from exc

    payload.overall_score = max(0, min(100, payload.overall_score))
    return payload
