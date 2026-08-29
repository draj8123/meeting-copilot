# Meeting Copilot

[![Python](https://img.shields.io/badge/python-3.12-blue?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Docker](https://img.shields.io/badge/docker-ready-2496ED?logo=docker&logoColor=white)](Dockerfile)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

**A real-time AI copilot for live sales and technical calls** — it listens, transcribes locally, and streams live discovery questions, risk flags, and suggested talking points to the person on the call, all routed through an AI gateway instead of hardcoded to one model vendor.

## Why I built this

I kept seeing the same pattern in customer calls: the person leading the meeting is too busy listening and talking to also take notes, think three steps ahead, and remember every relevant detail from the last touchpoint. Most "AI notetaker" tools solve half of that — they summarize *after* the call ends, which is too late to change how the meeting itself goes.

Meeting Copilot is built to close that gap. It transcribes speech locally (no audio ever leaves the machine), and every ~20 seconds pushes the running transcript through an LLM to produce a live, structured picture of the conversation — a summary, discovery questions, technical risks, recommendations, and action items — updated incrementally as the meeting progresses. It also detects when the other side asks a direct question and drafts a spoken-length answer in real time.

Rather than call an LLM API directly, all model traffic is routed through **Kong AI Gateway**, so the model backend, auth, rate limiting, and observability are policy-driven infrastructure — not something buried in application code.

## Features

- **Local, private transcription** — audio never leaves the machine; speech-to-text runs on-device via `faster-whisper`
- **Live structured copilot** — incrementally updated summary, discovery questions, technical risks, recommendations, and action items
- **Real-time Q&A assistance** — detects a direct question mid-conversation and drafts a concise, speakable answer
- **Persona-driven prompting** — swap between CSM and Solutions Engineer personas (or add your own) via YAML, each with its own system prompt and tool access
- **Pluggable AI backend** — all LLM calls go through Kong AI Gateway, decoupling the app from any single model provider
- **RAG-ready** — optional ChromaDB-backed retrieval for grounding answers in your own knowledge base
- **Two front doors** — a live terminal dashboard (`run_copilot.py`) for solo use, and a FastAPI backend (`src/main.py`) with WebSocket audio streaming for a future desktop client
- **Session persistence** — every meeting is saved to disk as a structured folder (transcript, summary, action items, risks) for later reference — see [Architecture](docs/architecture.md) for the on-disk layout
- **Extensible tool registry** — stubbed integrations for Jira, Salesforce, GitHub, Slack, and Confluence, ready to wire up to real APIs

## Architecture

```mermaid
flowchart LR
    subgraph Capture["Local Machine"]
        MIC[Microphone / Aggregate Device]
        VAD[VAD Accumulator]
        WHISPER[faster-whisper<br/>local transcription]
        MIC --> VAD --> WHISPER
    end

    subgraph App["Application Core"]
        TM[Transcript Manager<br/>rolling context window]
        CE[Copilot Engine<br/>async dispatch loop]
        WHISPER --> TM --> CE
    end

    subgraph Gateway["Kong AI Gateway"]
        KONG[Model routing, auth,<br/>rate limiting, observability]
    end

    subgraph Model["LLM Backend"]
        LLM[Gemini / any configured model]
    end

    CE -->|prompt + prior state| KONG --> LLM
    LLM -->|structured response| KONG --> CE

    subgraph Output["Live Output"]
        UI[Terminal Dashboard /<br/>WebSocket Client]
        STORE[Meeting Store<br/>disk persistence]
    end

    CE --> UI
    CE --> STORE

    subgraph RAG["Optional RAG"]
        CHROMA[(ChromaDB)]
    end
    CE -.->|context retrieval| CHROMA
```

See [docs/architecture.md](docs/architecture.md) for a component-by-component breakdown.

## Tech Stack

| Layer | Technology |
|---|---|
| Speech-to-text | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (local, CPU/CUDA) |
| Backend API | [FastAPI](https://fastapi.tiangolo.com/) + Uvicorn |
| AI Gateway | [Kong AI Gateway](https://konghq.com/products/kong-ai-gateway) / Konnect |
| Vector store (optional RAG) | [ChromaDB](https://www.trychroma.com/) |
| Session state | Redis (with in-memory fallback) |
| Terminal UI | [Rich](https://github.com/Textualize/rich) |
| Audio I/O | `sounddevice`, `soundfile` |
| Containerization | Docker / Docker Compose |
| Language | Python 3.12 |

## Installation

### Prerequisites
- Python 3.12+
- `ffmpeg` (required by `faster-whisper`)
- A Kong AI Gateway / Konnect endpoint (or point `KONNECT_AI_GATEWAY_URL` at any OpenAI-compatible chat completions route)
- macOS users capturing both sides of a call: see [docs/macos_zoom_setup.md](docs/macos_zoom_setup.md) to set up an Aggregate Device

### Setup

```bash
git clone https://github.com/draj8123/meeting-copilot.git
cd meeting-copilot

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env with your Kong AI Gateway URL and API key
```

## Usage

### Option A — Live terminal dashboard (fastest way to try it)

```bash
python run_copilot.py --auto-device
```

This lists available audio devices, auto-selects the best capture device (an Aggregate Device if one exists, falling back to your default mic), loads Whisper, and opens a live dashboard with the running transcript alongside the copilot's summary, discovery questions, risks, recommendations, and action items. Every meeting is saved to `meetings/<date>_<name>/` on exit.

Useful flags:

```bash
python run_copilot.py --device 2                # pin a specific input device by index
python run_copilot.py --meeting-name acme-demo  # label the session folder
python run_copilot.py --copilot-interval 15     # seconds between AI updates
```

The available audio devices are always listed at startup, before capture begins.

### Option B — FastAPI backend (for a future desktop/web client)

```bash
docker compose up -d --build
# or, without Docker:
uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload
```

Exposes a WebSocket endpoint (`/meetings/{meeting_id}/stream`) for streaming audio in, and a REST API under `/meetings` for meeting lifecycle and retrieval. See the [Makefile](Makefile) for the full set of `make` targets (`build`, `up`, `down`, `logs`, `test`, `clean`).

## Screenshots

> _Add a screenshot or short screen recording of the live dashboard here — e.g. `docs/images/dashboard.png`_

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Only your own voice is transcribed, not the other participant | You're capturing the default mic only. Use `--auto-device` or `--prefer-device <name>` to select an Aggregate/virtual device — see [docs/macos_zoom_setup.md](docs/macos_zoom_setup.md) |
| `GEMINI_API_KEY` / `KONNECT_API_KEY` warnings on startup | Copy `.env.example` to `.env` and fill in real values, or export them in your shell |
| Copilot panel never updates | Check `--copilot-interval` hasn't been set too high, and confirm the Kong AI Gateway URL in `.env` is reachable |
| RAG search returns nothing | RAG is disabled by default (`DISABLE_RAG=true`). Set it to `false` and configure a running ChromaDB instance to enable it |
| Redis connection errors | Redis is optional — the memory store falls back to an in-process store when `REDIS_HOST` is unset |

## Roadmap

- [ ] Desktop client (Tauri/Electron) consuming the WebSocket API
- [ ] Speaker diarization (attribute transcript lines to specific participants)
- [ ] Wire the stubbed Jira/Salesforce/Slack/Confluence tools to real APIs
- [ ] Post-meeting CRM sync (auto-push action items and summary)
- [ ] Multi-language transcription support
- [ ] Automated test coverage for the application/infrastructure layers

## License

Distributed under the MIT License — see [LICENSE](LICENSE) for details.
