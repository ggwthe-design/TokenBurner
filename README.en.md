# TokenBurner

A Windows desktop tool that burns through your **own** API key quota with continuous
concurrent requests. Useful for load-testing your own gateway, verifying billing
pipelines, testing rate limits, or simply exhausting a throwaway test key.

> Only use this against accounts you own. Using it to hammer other people's services,
> bypass billing, or inflate usage is abuse.

## Features

- **Three speed tiers**: slow (~6s), normal (~1.5s), turbo (~0.15s per request per worker).
  Switching to turbo always shows a modal cost warning.
- **Concurrency 1-99** with live RPM and token/sec estimates.
- **Fetch models from the endpoint**; only fetched models can be selected.
- **Connection test required** before Start becomes clickable; any change invalidates it.
- **Optional agent request headers** (Codex CLI, Claude Code, Gemini CLI, Cursor, ...).
- **Human mode / Machine mode** content generation.
- **Four wire protocols**: OpenAI Responses, OpenAI Chat, Anthropic Messages, Gemini.
- **True streaming** with real cancellation and usage-based token accounting.
- **Per-Monitor V2 DPI aware** UI.

## Quick start

Download `TokenBurner.exe` from Releases and double-click. Or run from source:

```powershell
pip install -r requirements.txt
python main.py
```

Then: **URL + Key -> Fetch models -> Select model -> Connection test -> Choose speed/concurrency -> Start**.

## Protocols

| Protocol | Path | Auth | Stream event |
|---|---|---|---|
| OpenAI Responses | `/v1/responses` | `Bearer` | `response.output_text.delta` |
| OpenAI Chat | `/v1/chat/completions` | `Bearer` | `choices[0].delta.content` |
| Anthropic Messages | `/v1/messages` | `x-api-key` | `content_block_delta` |
| Gemini | `/v1beta/models/{m}:generateContent` | `x-goog-api-key` | `candidates[].content.parts[].text` |

Protocol != auth != fingerprint != path. A relay that only accepts Chat Completions
must be locked to **OpenAI Chat** explicitly.

## Build

```powershell
pip install -r requirements-dev.txt
pwsh -File .\build.ps1
```

Output: `dist\TokenBurner.exe` (single file, no installer).

## Tests

```powershell
python run_tests.py
```

Runs 74 assertions against a local mock server (protocols 25, engine 16, UI 33).

## License

MIT. See [LICENSE](LICENSE).
