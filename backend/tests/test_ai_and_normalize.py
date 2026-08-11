from app.schemas.meetings import MeetingInsightsPayload, NormalizedTranscript, NormalizedSegment
from app.services.ai_service import empty_insights, validate_insights
from app.services.meeting_service import participant_display_name


def test_validate_insights_ok():
    payload = validate_insights(
        {
            "summary": "We planned a launch.",
            "key_points": ["Launch Friday"],
            "decisions": ["Ship v1"],
            "action_items": [{"task": "Prepare deployment", "owner": "Ahmed", "deadline": None}],
            "open_questions": ["Who monitors?"],
        }
    )
    assert payload.summary.startswith("We planned")
    assert payload.action_items[0].owner == "Ahmed"


def test_validate_insights_rejects_bad_shape():
    try:
        validate_insights({"summary": 123})
        assert False
    except Exception:
        pass


def test_empty_insights():
    empty = empty_insights()
    assert empty.key_points == []
    assert isinstance(empty, MeetingInsightsPayload)


def test_normalized_transcript_model():
    t = NormalizedTranscript(
        meeting_id="m1",
        participants=[],
        segments=[NormalizedSegment(speaker="A", text="Hello", start=0, end=1)],
    )
    assert t.provider == "google_meet"
    assert t.segments[0].text == "Hello"


def test_participant_display_name():
    assert participant_display_name({"signedinUser": {"displayName": "Abdullah"}}) == "Abdullah"
    assert participant_display_name({"anonymousUser": {"displayName": "Guest"}}) == "Guest"
