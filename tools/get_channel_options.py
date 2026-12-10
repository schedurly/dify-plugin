from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from schedurly_api import respond


class GetChannelOptionsTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        channel_id = tool_parameters.get("channel_id")
        yield from respond(self, lambda client: client.get_channel_options(channel_id))
