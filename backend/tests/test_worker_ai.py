from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.schemas.meetings import NormalizedTranscript, NormalizedSegment
from app.services import ai_service


def test_process_empty_transcript_no_openai():
    normalized = NormalizedTranscript(meeting_id=str(uuid4()), segments=[])
    result = ai_service.process_normalized_transcript(normalized)
    assert result.key_points == []
    assert "No transcript" in result.summary


@patch("app.services.ai_service._complete_json")
def test_process_short_transcript(mock_complete):
    mock_complete.return_value = {
        "summary": "Discussed launch",
        "key_points": ["Ship Friday"],
        "decisions": ["Go"],
        "action_items": [{"task": "Deploy", "owner": None, "deadline": None}],
        "open_questions": [],
    }
    normalized = NormalizedTranscript(
        meeting_id=str(uuid4()),
        segments=[NormalizedSegment(speaker="A", text="Let's ship Friday.", start=1, end=2)],
    )
    result = ai_service.process_normalized_transcript(normalized)
    assert result.summary == "Discussed launch"
    assert mock_complete.called
