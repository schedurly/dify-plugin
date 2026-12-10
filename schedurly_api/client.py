"""Small HTTPS client for the Schedurly REST API (https://schedurly.com/docs/api).

Every request goes to the fixed base URL below. Error messages never include
the API key.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from typing import Any
from urllib.parse import quote

import requests

API_BASE_URL = "https://api.schedurly.com/v1"
# (connect timeout, read timeout) in seconds.
REQUEST_TIMEOUT = (10, 30)
USER_AGENT = "schedurly-dify-plugin/0.1.0"

ANALYTICS_RANGES = (7, 30, 90)
MAX_CHANNELS = 30
MAX_CONTENT_LENGTH = 10000
MIN_LIMIT, MAX_LIMIT, DEFAULT_LIMIT = 1, 100, 25

_OBJECT_ID_RE = re.compile(r"^[a-fA-F0-9]{24}$")
_IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")


class SchedurlyError(Exception):
    """A request failed or the input cannot be sent. The message is safe to show."""

    def __init__(
        self,
        message: str,
        status: int | None = None,
        code: str | None = None,
        retry_after: int | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.retry_after = retry_after


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def require_object_id(value: Any, field: str) -> str:
    text = _text(value)
    if not _OBJECT_ID_RE.match(text):
        raise SchedurlyError(f"{field} must be a 24-character Schedurly ID.")
    return text


def optional_object_id(value: Any, field: str) -> str | None:
    if _text(value) == "":
        return None
    return require_object_id(value, field)


def parse_channel_ids(value: Any) -> list[str]:
    """Accept a comma, space or newline separated string, or a list."""
    if isinstance(value, (list, tuple)):
        parts = [_text(item) for item in value]
    else:
        parts = re.split(r"[\s,]+", _text(value))
    ids = [part for part in parts if part]
    if not ids:
        raise SchedurlyError("Provide at least one channel ID. Use List channels to find them.")
    if len(ids) > MAX_CHANNELS:
        raise SchedurlyError(f"A post can go to at most {MAX_CHANNELS} channels.")
    for channel_id in ids:
        require_object_id(channel_id, "Each channel ID")
    if len(set(ids)) != len(ids):
        raise SchedurlyError("List each channel ID once.")
    return ids


def parse_content(value: Any) -> str:
    content = "" if value is None else str(value)
    if not content.strip():
        raise SchedurlyError("Post content is required.")
    if len(content) > MAX_CONTENT_LENGTH:
        raise SchedurlyError(f"Post content can be at most {MAX_CONTENT_LENGTH} characters.")
    return content


def parse_schedule_date(value: Any) -> str:
    """Require an ISO 8601 timestamp that includes a timezone offset."""
    text = _text(value)
    if not text:
        raise SchedurlyError("A schedule date is required, for example 2026-12-14T09:00:00-05:00.")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError as err:
        raise SchedurlyError(
            "Use an ISO 8601 schedule date with a timezone, for example 2026-12-14T09:00:00-05:00."
        ) from err
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SchedurlyError(
            "Add a timezone to the schedule date, for example 2026-12-14T09:00:00-05:00 or 2026-12-14T14:00:00Z."
        )
    return text


def parse_json_object(value: Any, field: str) -> dict[str, Any] | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(str(value))
    except json.JSONDecodeError as err:
        raise SchedurlyError(f"{field} must be a JSON object.") from err
    if not isinstance(parsed, dict):
        raise SchedurlyError(f"{field} must be a JSON object.")
    return parsed


def parse_limit(value: Any) -> int:
    if value is None or _text(value) == "":
        return DEFAULT_LIMIT
    try:
        limit = int(float(value))
    except (TypeError, ValueError) as err:
        raise SchedurlyError(f"Limit must be a number from {MIN_LIMIT} to {MAX_LIMIT}.") from err
    if not MIN_LIMIT <= limit <= MAX_LIMIT:
        raise SchedurlyError(f"Limit must be a number from {MIN_LIMIT} to {MAX_LIMIT}.")
    return limit


def parse_range(value: Any) -> int:
    if value is None or _text(value) == "":
        return 30
    try:
        days = int(float(value))
    except (TypeError, ValueError) as err:
        raise SchedurlyError("Range must be 7, 30 or 90 days.") from err
    if days not in ANALYTICS_RANGES:
        raise SchedurlyError("Range must be 7, 30 or 90 days.")
    return days


def resolve_idempotency_key(value: Any) -> str:
    """Reuse a caller-supplied key when retrying, otherwise create a new one."""
    text = _text(value)
    if not text:
        return f"dify-{uuid.uuid4().hex}"
    if not _IDEMPOTENCY_KEY_RE.match(text):
        raise SchedurlyError(
            "Idempotency key must be 16 to 128 letters, numbers, hyphens or underscores."
        )
    return text


def build_post_body(
    params: dict[str, Any],
    *,
    schedule: bool,
) -> dict[str, Any]:
    """Build the POST /posts body from tool parameters.

    Without a schedule date the post is saved as a draft. Scheduling always
    sends confirmPublish: true together with the schedule date.
    """
    body: dict[str, Any] = {
        "content": parse_content(params.get("content")),
        "channelIds": parse_channel_ids(params.get("channel_ids")),
    }
    draft_id = optional_object_id(params.get("draft_id"), "Draft ID")
    if draft_id:
        body["draftId"] = draft_id
    media_id = optional_object_id(params.get("media_id"), "Media ID")
    if media_id:
        body["mediaId"] = media_id
    per_platform = parse_json_object(params.get("per_platform"), "Platform settings")
    if per_platform:
        body["perPlatform"] = per_platform
    social_settings = parse_json_object(params.get("social_settings"), "Channel settings")
    if social_settings:
        body["socialSettings"] = social_settings
    if schedule:
        body["scheduleDate"] = parse_schedule_date(params.get("schedule_date"))
        body["confirmPublish"] = True
    return body


# ---------------------------------------------------------------------------
# HTTP client
# ---------------------------------------------------------------------------


def _error_message(status: int, server_message: str | None, retry_after: int | None) -> str:
    detail = f" {server_message}" if server_message else ""
    if status == 400:
        return f"Schedurly could not accept this request.{detail}"
    if status == 401:
        return (
            "The Schedurly API key is invalid or was disabled. "
            "Create a new key in Schedurly under API & integrations."
        )
    if status == 403:
        return f"This API key cannot do that. Check the key's permissions and your plan.{detail}"
    if status == 404:
        return "That item was not found in your Schedurly account."
    if status == 409:
        return (
            "This request conflicts with another request or a post that is already being processed."
            f"{detail} Check List posts before creating anything new."
        )
    if status == 429:
        wait = f" Retry after {retry_after} seconds." if retry_after else " Wait a minute and retry."
        return f"Schedurly rate limit reached.{wait}"
    if status >= 500:
        return "Schedurly could not complete this request. Retry it later with the same idempotency key."
    return f"Schedurly returned HTTP {status}.{detail}"


class SchedurlyClient:
    def __init__(
        self,
        api_key: str,
        *,
        session: requests.Session | None = None,
        base_url: str = API_BASE_URL,
    ):
        key = _text(api_key)
        if not key:
            raise SchedurlyError("Add your Schedurly API key to the plugin credentials.", status=401)
        self._auth_header = f"Bearer {key}"
        self._session = session or requests.Session()
        self._base_url = base_url.rstrip("/")

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> Any:
        headers = {
            "Authorization": self._auth_header,
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if json_body is not None:
            headers["Content-Type"] = "application/json"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        url = f"{self._base_url}{path}"

        response = None
        # One retry after a network failure. Writes are safe to repeat because
        # POST /posts carries the same Idempotency-Key and DELETE is idempotent.
        for attempt in range(2):
            try:
                response = self._session.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=headers,
                    timeout=REQUEST_TIMEOUT,
                )
                break
            except (requests.ConnectionError, requests.Timeout) as err:
                if attempt == 1:
                    raise SchedurlyError(
                        "Could not reach Schedurly. Retry with the same idempotency key."
                    ) from err

        assert response is not None
        if response.status_code >= 400:
            raise self._to_error(response)
        if not response.content:
            return {}
        try:
            return response.json()
        except ValueError as err:
            raise SchedurlyError("Schedurly returned an unexpected response.") from err

    @staticmethod
    def _to_error(response: requests.Response) -> SchedurlyError:
        server_message = None
        code = None
        try:
            payload = response.json()
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict):
                server_message = error.get("message")
                code = error.get("code")
        except ValueError:
            pass
        retry_after = None
        header = response.headers.get("Retry-After")
        if header and header.strip().isdigit():
            retry_after = int(header.strip())
        status = response.status_code
        return SchedurlyError(
            _error_message(status, server_message, retry_after),
            status=status,
            code=code,
            retry_after=retry_after,
        )

    # -- Endpoints ----------------------------------------------------------

    def get_account(self) -> Any:
        return self.request("GET", "/account")

    def list_channels(self) -> Any:
        return self.request("GET", "/channels")

    def get_channel_options(self, channel_id: str) -> Any:
        channel_id = require_object_id(channel_id, "Channel ID")
        return self.request("GET", f"/channels/{quote(channel_id)}/options")

    def get_channel_analytics(self, channel_id: str, days: int) -> Any:
        channel_id = require_object_id(channel_id, "Channel ID")
        days = parse_range(days)
        return self.request("GET", f"/channels/{quote(channel_id)}/analytics", params={"range": days})

    def list_media(self, limit: int = DEFAULT_LIMIT, before: str | None = None) -> Any:
        return self.request("GET", "/media", params=self._page_params(limit, before))

    def list_posts(self, limit: int = DEFAULT_LIMIT, before: str | None = None) -> Any:
        return self.request("GET", "/posts", params=self._page_params(limit, before))

    def get_post(self, post_id: str) -> Any:
        post_id = require_object_id(post_id, "Post ID")
        return self.request("GET", f"/posts/{quote(post_id)}")

    def create_post(self, body: dict[str, Any], idempotency_key: str) -> Any:
        try:
            return self.request("POST", "/posts", json_body=body, idempotency_key=idempotency_key)
        except SchedurlyError as err:
            # After a lost or failed write the caller needs the key to retry
            # without creating a second post.
            if err.status is None or err.status >= 500 or err.status == 409:
                err.message = f"{err.message} Idempotency key: {idempotency_key}"
                err.args = (err.message,)
            raise

    def cancel_post(self, post_id: str) -> Any:
        post_id = require_object_id(post_id, "Post ID")
        return self.request("DELETE", f"/posts/{quote(post_id)}")

    @staticmethod
    def _page_params(limit: Any, before: Any) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": parse_limit(limit)}
        cursor = optional_object_id(before, "Cursor")
        if cursor:
            params["before"] = cursor
        return params
