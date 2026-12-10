from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from schedurly_api import respond


class CancelPostTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        post_id = tool_parameters.get("post_id")
        yield from respond(self, lambda client: client.cancel_post(post_id))
