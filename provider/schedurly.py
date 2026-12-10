from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from schedurly_api import SchedurlyClient, SchedurlyError


class SchedurlyProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        """Check the API key with a read-only GET /account request."""
        try:
            SchedurlyClient(credentials.get("api_key", "")).get_account()
        except SchedurlyError as err:
            if err.status == 403:
                raise ToolProviderCredentialValidationError(
                    "This API key needs the channels:read permission. "
                    "Edit the key in Schedurly under API & integrations."
                ) from err
            raise ToolProviderCredentialValidationError(err.message) from err
        except Exception as err:
            raise ToolProviderCredentialValidationError(
                "Could not verify the Schedurly API key. Try again."
            ) from err
