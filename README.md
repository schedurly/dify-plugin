# Schedurly

The social media scheduler built for AI agents. Your agent writes a native post for each network, schedules it with your approval and tracks how it performs.

- Author: schedurly
- Website: https://schedurly.com
- API documentation: https://schedurly.com/docs/api
- Source repository: https://github.com/schedurly/dify-plugin
- Support: contact@schedurly.com
- Privacy policy: https://schedurly.com/privacy

## Tools

| Tool | What it does |
| --- | --- |
| List channels | Lists your connected social accounts and their channel IDs. |
| Get channel options | Reads the publishing options and required settings for one channel. |
| Create draft | Saves a post as a draft without scheduling it. |
| Schedule post | Schedules a post for a set time. Only schedule after the user approved the exact post, time and channels. |
| Cancel post | Cancels a draft or scheduled post before publishing starts. |
| List posts | Lists drafts, scheduled posts and completed posts with their statuses. |
| Get post | Reads one post's status and publishing results. |
| Get channel analytics | Reads a channel's performance over 7, 30 or 90 days. |
| List media | Lists images and videos in your Schedurly media library. |

## Setup

1. Sign in to [Schedurly](https://schedurly.com) and connect the social accounts you want to post to.
2. Open **API & integrations**, create an API key and choose its permissions. Copy the key when it appears.
3. In Dify, install the Schedurly plugin from the Marketplace.
4. Open **Tools → Schedurly → Authorize**, paste the API key and save. Dify checks the key with Schedurly before saving it, so the key needs at least the `channels:read` permission.

### API key permissions

Give the key the permissions for the tools you plan to use:

- `channels:read` for List channels and Get channel options
- `posts:read` for List posts, Get post and List media
- `posts:write` for Create draft, Schedule post and Cancel post
- `analytics:read` for Get channel analytics

Disabling or deleting the key in Schedurly removes its access immediately.

## Usage

Add the Schedurly tools to an Agent, Chatflow or Workflow app. A typical agent flow:

1. **List channels** to get channel IDs.
2. **Get channel options** for each channel you plan to post to, and show the user any privacy, audience or consent choices.
3. **Create draft** with a native post for each network, then show the user the text, channels and proposed time.
4. After the user approves the exact post, time and channels, call **Schedule post** with the same values and an ISO 8601 time that includes a timezone, for example `2026-12-14T09:00:00-05:00`.
5. **Get post** or **List posts** to check publishing results, and **Get channel analytics** to see how each channel performs.

A suggested agent instruction:

```text
Save every post as a draft first. Show me the text, channels and time, and only schedule posts I approve.
Do not choose privacy, audience or consent settings for me.
```

### Parameters worth knowing

- **Channel IDs** accepts several IDs separated by commas. A post can go to up to 30 channels.
- **Media ID** attaches an image or video from your media library. Use **List media** to find it. Upload new media in Schedurly.
- **Platform settings** is a JSON object keyed by platform name (`youtube`, `tiktok`, `instagram`, `pinterest`) with the settings that **Get channel options** lists as required. **Channel settings** is a JSON object keyed by channel ID for other channels, such as a Slack or Discord destination.
- **Draft ID** schedules or updates an existing draft in place. Include all of its content and settings.
- **Idempotency key** stays empty for new posts; the plugin creates a new key for each request. To retry a request that timed out, pass the key from the error and the same values so Schedurly returns the existing post instead of creating another one.
- **Cancel post** only cancels posts that have not started publishing. It does not delete posts already published on a social network.

## Connection requirements

- The plugin calls `https://api.schedurly.com/v1` over HTTPS and sends the API key in the `Authorization: Bearer` header. Your Dify instance needs outbound HTTPS access to `api.schedurly.com`.
- Each Schedurly account can send up to 120 API requests per minute, including up to 20 analytics requests. When the limit is reached, the tool returns how many seconds to wait.
- The API is available on every Schedurly plan.

## Errors

| Status | Meaning |
| --- | --- |
| 400 | The input was not accepted. The message names the field to fix. |
| 401 | The API key is invalid or was disabled. Create a new key in API & integrations. |
| 403 | The key is missing a permission, or the plan does not include the action. |
| 404 | The channel or post does not exist in your account. |
| 409 | The post is already being processed. Check List posts before creating anything new. |
| 429 | Rate limit reached. Wait for the number of seconds in the message. |

## Development

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest
python -m pytest
dify plugin package . -o schedurly-0.1.0.difypkg
```

To test against a Dify instance, copy the remote debugging URL and key from **Plugins → Debug** in Dify into a local `.env` file (`INSTALL_METHOD=remote`, `REMOTE_INSTALL_URL`, `REMOTE_INSTALL_KEY`) and run `python -m main`.

## Contact

Questions and support: contact@schedurly.com
