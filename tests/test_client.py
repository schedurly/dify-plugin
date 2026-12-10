import json

import pytest
import requests

from schedurly_api.client import (
    API_BASE_URL,
    REQUEST_TIMEOUT,
    SchedurlyClient,
    SchedurlyError,
    build_post_body,
    parse_schedule_date,
    resolve_idempotency_key,
)

CHANNEL_A = "64b7f0c2a1b2c3d4e5f60718"
CHANNEL_B = "64b7f0c2a1b2c3d4e5f60719"
POST_ID = "6571a0b1c2d3e4f5a6b7c8d9"
MEDIA_ID = "6571a0b1c2d3e4f5a6b7c8da"
API_KEY = "sk_test_example_key_123"


class FakeResponse:
    def __init__(self, status=200, payload=None, headers=None, body=None):
        self.status_code = status
        self.headers = headers or {}
        if body is not None:
            self.content = body.encode()
        else:
            self.content = json.dumps(payload if payload is not None else {}).encode()

    def json(self):
        return json.loads(self.content)


class FakeSession:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def client_with(*responses):
    session = FakeSession(*responses)
    return SchedurlyClient(API_KEY, session=session), session


def test_get_account_sends_bearer_header_and_timeout():
    client, session = client_with(FakeResponse(payload={"id": "u1", "permissions": ["channels:read"]}))
    assert client.get_account() == {"id": "u1", "permissions": ["channels:read"]}
    call = session.calls[0]
    assert call["method"] == "GET"
    assert call["url"] == f"{API_BASE_URL}/account"
    assert call["headers"]["Authorization"] == f"Bearer {API_KEY}"
    assert call["headers"]["Accept"] == "application/json"
    assert "Idempotency-Key" not in call["headers"]
    assert call["timeout"] == REQUEST_TIMEOUT
    assert call["json"] is None


def test_base_url_is_fixed_https_endpoint():
    assert API_BASE_URL == "https://api.schedurly.com/v1"


def test_list_channels_path():
    client, session = client_with(FakeResponse(payload={"channels": []}))
    client.list_channels()
    assert session.calls[0]["url"] == f"{API_BASE_URL}/channels"


def test_channel_options_path():
    client, session = client_with(FakeResponse(payload={"platform": "x"}))
    client.get_channel_options(CHANNEL_A)
    assert session.calls[0]["url"] == f"{API_BASE_URL}/channels/{CHANNEL_A}/options"


@pytest.mark.parametrize("days", [7, 30, 90])
def test_channel_analytics_range(days):
    client, session = client_with(FakeResponse(payload={"status": "ready", "metrics": []}))
    client.get_channel_analytics(CHANNEL_A, days)
    call = session.calls[0]
    assert call["url"] == f"{API_BASE_URL}/channels/{CHANNEL_A}/analytics"
    assert call["params"] == {"range": days}


def test_channel_analytics_rejects_other_ranges():
    client, session = client_with()
    with pytest.raises(SchedurlyError, match="7, 30 or 90"):
        client.get_channel_analytics(CHANNEL_A, 14)
    assert session.calls == []


def test_list_posts_pagination_params():
    client, session = client_with(FakeResponse(payload={"posts": [], "nextCursor": None}))
    client.list_posts(10, POST_ID)
    call = session.calls[0]
    assert call["url"] == f"{API_BASE_URL}/posts"
    assert call["params"] == {"limit": 10, "before": POST_ID}


def test_list_posts_defaults():
    client, session = client_with(FakeResponse(payload={"posts": []}))
    client.list_posts(None, "")
    assert session.calls[0]["params"] == {"limit": 25}


def test_list_media_path():
    client, session = client_with(FakeResponse(payload={"media": []}))
    client.list_media(5)
    assert session.calls[0]["url"] == f"{API_BASE_URL}/media"
    assert session.calls[0]["params"] == {"limit": 5}


@pytest.mark.parametrize("limit", [0, 101, "abc"])
def test_list_posts_rejects_bad_limit(limit):
    client, session = client_with()
    with pytest.raises(SchedurlyError, match="Limit"):
        client.list_posts(limit)
    assert session.calls == []


def test_get_and_cancel_post_paths():
    client, session = client_with(FakeResponse(payload={"post": {}}), FakeResponse(payload={"canceled": True}))
    client.get_post(POST_ID)
    assert client.cancel_post(POST_ID) == {"canceled": True}
    assert session.calls[0]["method"] == "GET"
    assert session.calls[0]["url"] == f"{API_BASE_URL}/posts/{POST_ID}"
    assert session.calls[1]["method"] == "DELETE"
    assert session.calls[1]["url"] == f"{API_BASE_URL}/posts/{POST_ID}"


@pytest.mark.parametrize("bad_id", ["", "123", "../account", "zzzzzzzzzzzzzzzzzzzzzzzz"])
def test_ids_are_validated_before_any_request(bad_id):
    client, session = client_with()
    with pytest.raises(SchedurlyError):
        client.get_post(bad_id)
    assert session.calls == []


def test_create_post_sends_json_and_idempotency_key():
    client, session = client_with(FakeResponse(payload={"post": {"id": POST_ID, "status": "draft"}}))
    body = {"content": "Hello", "channelIds": [CHANNEL_A]}
    client.create_post(body, "dify-0123456789abcdef")
    call = session.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == f"{API_BASE_URL}/posts"
    assert call["json"] == body
    assert call["headers"]["Idempotency-Key"] == "dify-0123456789abcdef"
    assert call["headers"]["Content-Type"] == "application/json"


def test_draft_body_has_no_schedule_or_confirmation():
    body = build_post_body({"content": "Hello world", "channel_ids": f"{CHANNEL_A}, {CHANNEL_B}"}, schedule=False)
    assert body == {"content": "Hello world", "channelIds": [CHANNEL_A, CHANNEL_B]}


def test_draft_ignores_schedule_date_parameter():
    body = build_post_body(
        {"content": "Hi", "channel_ids": CHANNEL_A, "schedule_date": "2026-12-14T09:00:00Z"},
        schedule=False,
    )
    assert "scheduleDate" not in body
    assert "confirmPublish" not in body


def test_schedule_body_confirms_publish_with_date_and_options():
    body = build_post_body(
        {
            "content": "Launch day",
            "channel_ids": [CHANNEL_A],
            "schedule_date": "2026-12-14T09:00:00-05:00",
            "media_id": MEDIA_ID,
            "draft_id": POST_ID,
            "per_platform": '{"youtube": {"title": "Launch", "privacyLevel": "public"}}',
            "social_settings": {CHANNEL_A: {"destination": "C123"}},
        },
        schedule=True,
    )
    assert body == {
        "content": "Launch day",
        "channelIds": [CHANNEL_A],
        "draftId": POST_ID,
        "mediaId": MEDIA_ID,
        "perPlatform": {"youtube": {"title": "Launch", "privacyLevel": "public"}},
        "socialSettings": {CHANNEL_A: {"destination": "C123"}},
        "scheduleDate": "2026-12-14T09:00:00-05:00",
        "confirmPublish": True,
    }


def test_schedule_requires_date():
    with pytest.raises(SchedurlyError, match="schedule date is required"):
        build_post_body({"content": "Hi", "channel_ids": CHANNEL_A}, schedule=True)


@pytest.mark.parametrize("value", ["2026-12-14T09:00:00Z", "2026-12-14T09:00:00+02:00", "2026-12-14T09:00:00.000-05:00"])
def test_schedule_date_accepts_timezones(value):
    assert parse_schedule_date(value) == value


@pytest.mark.parametrize("value", ["2026-12-14T09:00:00", "next monday", "2026-12-14"])
def test_schedule_date_rejects_missing_timezone(value):
    with pytest.raises(SchedurlyError):
        parse_schedule_date(value)


def test_post_body_validation():
    with pytest.raises(SchedurlyError, match="content is required"):
        build_post_body({"content": "  ", "channel_ids": CHANNEL_A}, schedule=False)
    with pytest.raises(SchedurlyError, match="at least one channel"):
        build_post_body({"content": "Hi", "channel_ids": ""}, schedule=False)
    with pytest.raises(SchedurlyError, match="once"):
        build_post_body({"content": "Hi", "channel_ids": f"{CHANNEL_A},{CHANNEL_A}"}, schedule=False)
    with pytest.raises(SchedurlyError, match="at most 30"):
        build_post_body({"content": "Hi", "channel_ids": ",".join(f"{i:024x}" for i in range(31))}, schedule=False)
    with pytest.raises(SchedurlyError, match="at most 10000"):
        build_post_body({"content": "x" * 10001, "channel_ids": CHANNEL_A}, schedule=False)
    with pytest.raises(SchedurlyError, match="JSON object"):
        build_post_body({"content": "Hi", "channel_ids": CHANNEL_A, "per_platform": "[1]"}, schedule=False)
    with pytest.raises(SchedurlyError, match="JSON object"):
        build_post_body({"content": "Hi", "channel_ids": CHANNEL_A, "social_settings": "{oops"}, schedule=False)


def test_idempotency_keys_are_unique_and_reusable():
    first = resolve_idempotency_key(None)
    second = resolve_idempotency_key("")
    assert first != second
    assert first.startswith("dify-") and len(first) >= 16
    assert resolve_idempotency_key("retry_key_0123456789") == "retry_key_0123456789"
    with pytest.raises(SchedurlyError):
        resolve_idempotency_key("short")
    with pytest.raises(SchedurlyError):
        resolve_idempotency_key("has spaces in the key!!")


@pytest.mark.parametrize(
    "status,needle",
    [
        (400, "could not accept"),
        (401, "invalid or was disabled"),
        (403, "permissions"),
        (404, "not found"),
        (409, "conflicts"),
        (500, "Retry it later"),
    ],
)
def test_error_statuses_map_to_messages(status, needle):
    payload = {"error": {"code": "x", "message": "server detail"}}
    client, _ = client_with(FakeResponse(status=status, payload=payload))
    with pytest.raises(SchedurlyError) as info:
        client.list_channels()
    assert info.value.status == status
    assert needle in info.value.message
    assert API_KEY not in info.value.message


def test_rate_limit_reports_retry_after():
    client, _ = client_with(FakeResponse(status=429, payload={"error": {"message": "slow"}}, headers={"Retry-After": "60"}))
    with pytest.raises(SchedurlyError) as info:
        client.list_posts()
    assert info.value.retry_after == 60
    assert "Retry after 60 seconds" in info.value.message


def test_non_json_error_body():
    client, _ = client_with(FakeResponse(status=502, body="<html>bad gateway</html>"))
    with pytest.raises(SchedurlyError) as info:
        client.list_channels()
    assert info.value.status == 502


def test_network_failure_retries_once_with_same_idempotency_key():
    client, session = client_with(
        requests.Timeout("timed out"),
        FakeResponse(payload={"post": {"id": POST_ID}}),
    )
    result = client.create_post({"content": "Hi", "channelIds": [CHANNEL_A]}, "dify-abcdefabcdefabcdef")
    assert result == {"post": {"id": POST_ID}}
    assert len(session.calls) == 2
    keys = {call["headers"]["Idempotency-Key"] for call in session.calls}
    assert keys == {"dify-abcdefabcdefabcdef"}


def test_repeated_network_failure_returns_key_for_retry():
    client, session = client_with(requests.ConnectionError("down"), requests.ConnectionError("down"))
    with pytest.raises(SchedurlyError) as info:
        client.create_post({"content": "Hi", "channelIds": [CHANNEL_A]}, "dify-abcdefabcdefabcdef")
    assert "dify-abcdefabcdefabcdef" in info.value.message
    assert API_KEY not in info.value.message
    assert len(session.calls) == 2


def test_rate_limit_is_not_retried():
    client, session = client_with(FakeResponse(status=429, payload={}, headers={"Retry-After": "5"}))
    with pytest.raises(SchedurlyError):
        client.list_channels()
    assert len(session.calls) == 1


def test_missing_api_key():
    with pytest.raises(SchedurlyError, match="API key"):
        SchedurlyClient("  ")
