"""Shared glue between Dify tools and the Schedurly client."""

from __future__ import annotations

from collections.abc import Callable, Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from schedurly_api.client import SchedurlyClient


def respond(
    tool: Tool,
    action: Callable[[SchedurlyClient], Any],
) -> Generator[ToolInvokeMessage, None, None]:
    """Run one API call with the provider credential and return its JSON."""
    credentials = tool.runtime.credentials or {}
    client = SchedurlyClient(credentials.get("api_key", ""))
    result = action(client)
    if not isinstance(result, (dict, list)):
        result = {"result": result}
    yield tool.create_json_message(result)
