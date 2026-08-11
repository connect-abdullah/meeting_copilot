from app.integrations.google.pubsub import (
    TRANSCRIPT_FILE_GENERATED,
    decode_pubsub_push,
    extract_event_type,
    extract_transcript_resource,
    is_transcript_generated_event,
)
import base64
import json


def test_decode_pubsub_push():
    inner = {
        "type": TRANSCRIPT_FILE_GENERATED,
        "data": {"transcript": {"name": "conferenceRecords/abc/transcripts/xyz"}},
    }
    body = {
        "message": {
            "messageId": "msg-1",
            "data": base64.b64encode(json.dumps(inner).encode()).decode(),
            "attributes": {"ce-type": TRANSCRIPT_FILE_GENERATED},
        },
        "subscription": "projects/p/subscriptions/s",
    }
    decoded = decode_pubsub_push(body)
    assert decoded["message_id"] == "msg-1"
    assert extract_event_type(decoded["payload"], decoded["attributes"]) == TRANSCRIPT_FILE_GENERATED
    assert extract_transcript_resource(decoded["payload"]) == "conferenceRecords/abc/transcripts/xyz"
    assert is_transcript_generated_event(TRANSCRIPT_FILE_GENERATED)


def test_malformed_pubsub_raises():
    try:
        decode_pubsub_push({"message": {}})
        assert False, "expected ValueError"
    except ValueError:
        pass
