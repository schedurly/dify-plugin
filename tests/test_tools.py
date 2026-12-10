import importlib.util
import json
from pathlib import Path

import pytest
import requests
import yaml
from dify_plugin.entities.tool import ToolProviderConfiguration
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from schedurly_api.client import API_BASE_URL, SchedurlyError

ROOT = Path(__file__).resolve().parents[1]
CHANNEL_A = "64b7f0c2a1b2c3d4e5f60718"
POST_ID = "6571a0b1c2d3e4f5a6b7c8d9"
API_KEY = "sk_test_example_key_123"
TOOL_NAMES = [
    "list_channels",
    "get_channel_options",
    "create_draft",
    "schedule_post",
    "cancel_post",
    "list_posts",
    "get_post",
    "get_channel_analytics",
    "list_media",
]


class Recorder:
    """Replaces requests.Session.request so no request leaves the machine."""

    def __init__(self, status=200, payload=None):
        self.status = status
        self.payload = payload if payload is not None else {"ok": True}
        self.calls = []

    def __call__(self, session, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        response = requests.Response()
        response.status_code = self.status
        response._content = json.dumps(self.payload).encode()
        response.headers["Content-Type"] = "application/json"
        return response


@pytest.fixture
def http(monkeypatch):
    recorder = Recorder()
    def fake_request(session, method, url, **kwargs):
        return recorder(session, method, url, **kwargs)

    monkeypatch.setattr(requests.Session, "request", fake_request)
    return recorder


def load_class(relative_path, class_name):
    spec = importlib.util.spec_from_file_location(relative_path.replace("/", "_"), ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, class_name)


def tool_class(name):
    source = yaml.safe_load((ROOT / "tools" / f"{name}.yaml").read_text())["extra"]["python"]["source"]
    class_name = "".join(part.capitalize() for part in name.split("_")) + "Tool"
    return load_class(source, class_name)


def run_tool(name, params):
    tool = tool_class(name).from_credentials({"api_key": API_KEY})
    return list(tool._invoke(params))


def test_provider_yaml_matches_sdk_schema(monkeypatch):
    # The SDK resolves tool paths from the plugin root, as the runtime does.
    monkeypatch.chdir(ROOT)
    provider = yaml.safe_load((ROOT / "provider" / "schedurly.yaml").read_text())
    config = ToolProviderConfiguration(**provider)
    assert [tool.identity.name for tool in config.tools] == TOOL_NAMES
    assert config.credentials_schema[0].name == "api_key"
    assert config.credentials_schema[0].type.value == "secret-input"


def test_every_tool_file_exists_and_names_match():
    for name in TOOL_NAMES:
        data = yaml.safe_load((ROOT / "tools" / f"{name}.yaml").read_text())
        assert data["identity"]["name"] == name
        assert (ROOT / data["extra"]["python"]["source"]).is_file()


def test_schedule_description_requires_approval():
    data = yaml.safe_load((ROOT / "tools" / "schedule_post.yaml").read_text())
    phrase = "Only schedule after the user approved the exact post, time and channels."
    assert phrase in data["description"]["llm"]
    assert phrase in data["description"]["human"]["en_US"]


def test_list_channels_tool(http):
    http.payload = {"channels": [{"id": CHANNEL_A}]}
    messages = run_tool("list_channels", {})
    assert messages[0].message.json_object == {"channels": [{"id": CHANNEL_A}]}
    assert http.calls[0]["method"] == "GET"
    assert http.calls[0]["url"] == f"{API_BASE_URL}/channels"
    assert http.calls[0]["headers"]["Authorization"] == f"Bearer {API_KEY}"


def test_create_draft_tool(http):
    run_tool("create_draft", {"content": "Hello", "channel_ids": CHANNEL_A})
    call = http.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == f"{API_BASE_URL}/posts"
    assert call["json"] == {"content": "Hello", "channelIds": [CHANNEL_A]}
    assert call["headers"]["Idempotency-Key"].startswith("dify-")


def test_each_new_post_gets_a_distinct_idempotency_key(http):
    run_tool("create_draft", {"content": "One", "channel_ids": CHANNEL_A})
    run_tool("create_draft", {"content": "Two", "channel_ids": CHANNEL_A})
    keys = [call["headers"]["Idempotency-Key"] for call in http.calls]
    assert len(set(keys)) == 2


def test_schedule_post_tool(http):
    run_tool(
        "schedule_post",
        {
            "content": "Launch",
            "channel_ids": CHANNEL_A,
            "schedule_date": "2026-12-14T09:00:00-05:00",
            "idempotency_key": "retry_key_0123456789",
        },
    )
    call = http.calls[0]
    assert call["json"]["confirmPublish"] is True
    assert call["json"]["scheduleDate"] == "2026-12-14T09:00:00-05:00"
    assert call["headers"]["Idempotency-Key"] == "retry_key_0123456789"


def test_schedule_post_without_timezone_sends_nothing(http):
    with pytest.raises(SchedurlyError):
        run_tool("schedule_post", {"content": "x", "channel_ids": CHANNEL_A, "schedule_date": "2026-12-14T09:00"})
    assert http.calls == []


def test_cancel_get_options_analytics_and_lists(http):
    run_tool("cancel_post", {"post_id": POST_ID})
    run_tool("get_post", {"post_id": POST_ID})
    run_tool("get_channel_options", {"channel_id": CHANNEL_A})
    run_tool("get_channel_analytics", {"channel_id": CHANNEL_A, "range": "90"})
    run_tool("list_posts", {"limit": 10.0, "before": None})
    run_tool("list_media", {})
    assert [(c["method"], c["url"]) for c in http.calls] == [
        ("DELETE", f"{API_BASE_URL}/posts/{POST_ID}"),
        ("GET", f"{API_BASE_URL}/posts/{POST_ID}"),
        ("GET", f"{API_BASE_URL}/channels/{CHANNEL_A}/options"),
        ("GET", f"{API_BASE_URL}/channels/{CHANNEL_A}/analytics"),
        ("GET", f"{API_BASE_URL}/posts"),
        ("GET", f"{API_BASE_URL}/media"),
    ]
    assert http.calls[3]["params"] == {"range": 90}
    assert http.calls[4]["params"] == {"limit": 10}
    assert http.calls[5]["params"] == {"limit": 25}


def test_analytics_defaults_to_30_days(http):
    run_tool("get_channel_analytics", {"channel_id": CHANNEL_A})
    assert http.calls[0]["params"] == {"range": 30}


def provider():
    return load_class("provider/schedurly.py", "SchedurlyProvider")()


def test_credential_validation_calls_account(http):
    http.payload = {"id": "u1", "plan": "Pro", "permissions": ["channels:read"]}
    provider()._validate_credentials({"api_key": API_KEY})
    assert http.calls[0]["method"] == "GET"
    assert http.calls[0]["url"] == f"{API_BASE_URL}/account"
    assert http.calls[0]["headers"]["Authorization"] == f"Bearer {API_KEY}"


@pytest.mark.parametrize("status,needle", [(401, "invalid or was disabled"), (403, "channels:read"), (500, "Retry")])
def test_credential_validation_failures(http, status, needle):
    http.status = status
    http.payload = {"error": {"code": "x", "message": "nope"}}
    with pytest.raises(ToolProviderCredentialValidationError) as info:
        provider()._validate_credentials({"api_key": API_KEY})
    assert needle in str(info.value)
    assert API_KEY not in str(info.value)


def test_credential_validation_rejects_empty_key(http):
    with pytest.raises(ToolProviderCredentialValidationError):
        provider()._validate_credentials({"api_key": ""})
    assert http.calls == []
