from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from schedurly_api import build_post_body, resolve_idempotency_key, respond


class SchedulePostTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        # Sends confirmPublish: true with the schedule date. The tool description
        # tells the agent to call this only after the user approved the exact
        # post, time and channels.
        body = build_post_body(tool_parameters, schedule=True)
        key = resolve_idempotency_key(tool_parameters.get("idempotency_key"))
        yield from respond(self, lambda client: client.create_post(body, key))
