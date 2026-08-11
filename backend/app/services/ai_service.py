from __future__ import annotations

import json
from typing import Any

from openai import OpenAI
from pydantic import ValidationError

from app.core.config import settings
from app.core.logging import get_logger
from app.schemas.meetings import MeetingInsightsPayload, NormalizedTranscript

logger = get_logger(__name__)

SYSTEM_PROMPT = """You extract meeting intelligence from a normalized transcript.
Return ONLY valid JSON matching this schema:
{
  "summary": string,
  "key_points": string[],
  "decisions": string[],
  "action_items": [{"task": string, "owner": string|null, "deadline": string|null}],
  "open_questions": string[]
}
Rules:
- Never invent facts not present in the transcript.
- If owner or deadline is not mentioned, use null.
- If no decisions/action items/questions, use empty arrays.
- Be concise and faithful to the source.
"""


def _format_transcript(normalized: NormalizedTranscript) -> str:
    lines = []
    for seg in normalized.segments:
        speaker = seg.speaker or "Unknown"
        lines.append(f"{speaker}: {seg.text}")
    return "\n".join(lines)


def _chunk_text(text: str, chunk_size: int) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        # Prefer splitting on newline
        if end < len(text):
            nl = text.rfind("\n", start, end)
            if nl > start + chunk_size // 2:
                end = nl + 1
        chunks.append(text[start:end])
        start = end
    return chunks


def _client() -> OpenAI:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    return OpenAI(api_key=settings.openai_api_key)


def _complete_json(prompt: str) -> dict[str, Any]:
    client = _client()
    response = client.chat.completions.create(
        model=settings.openai_model,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    )
    content = response.choices[0].message.content or "{}"
    finish = response.choices[0].finish_reason
    if finish == "length":
        raise ValueError("AI output truncated")
    return json.loads(content)


def validate_insights(data: dict[str, Any]) -> MeetingInsightsPayload:
    return MeetingInsightsPayload.model_validate(data)


def empty_insights() -> MeetingInsightsPayload:
    return MeetingInsightsPayload(
        summary="No transcript content was available to analyze.",
        key_points=[],
        decisions=[],
        action_items=[],
        open_questions=[],
    )


def process_normalized_transcript(normalized: NormalizedTranscript) -> MeetingInsightsPayload:
    text = _format_transcript(normalized)
    if not text.strip():
        return empty_insights()

    logger.info("AI processing started meeting_id=%s chars=%s", normalized.meeting_id, len(text))

    if len(text) <= settings.ai_max_transcript_chars:
        raw = _complete_json(
            f"Participants: {[p.name for p in normalized.participants]}\n\nTranscript:\n{text}"
        )
        try:
            result = validate_insights(raw)
        except ValidationError as exc:
            raise ValueError(f"AI output invalid: {exc}") from exc
        logger.info("AI processing completed meeting_id=%s", normalized.meeting_id)
        return result

    # Map-reduce for long transcripts
    chunks = _chunk_text(text, settings.ai_chunk_size_chars)
    partials: list[dict[str, Any]] = []
    for i, chunk in enumerate(chunks):
        partial = _complete_json(
            f"This is chunk {i + 1}/{len(chunks)} of a long meeting transcript. "
            f"Extract partial insights. Do not invent facts.\n\n{chunk}"
        )
        partials.append(partial)

    synthesis_prompt = (
        "Synthesize the following partial meeting insights into one final JSON object. "
        "Deduplicate and do not invent new facts.\n\n"
        + json.dumps(partials)
    )
    raw = _complete_json(synthesis_prompt)
    try:
        result = validate_insights(raw)
    except ValidationError as exc:
        raise ValueError(f"AI output invalid: {exc}") from exc
    logger.info("AI processing completed (chunked) meeting_id=%s", normalized.meeting_id)
    return result
