# Architecture

This document walks through how audio becomes a live, structured copilot view — component by component, in the order data actually flows.

## End-to-end flow

```mermaid
flowchart TD
    A[Microphone / Aggregate Device] -->|raw PCM chunks| B[VAD Accumulator]
    B -->|complete phrase, silence-terminated| C[faster-whisper<br/>local transcription]
    C -->|text segment| D[Transcript Manager<br/>rolling context window]
    D -->|new segments since last dispatch| E[Copilot Engine]

    E -->|prompt: prior state + new transcript| F[Kong AI Gateway]
    F -->|routes to configured model| G[LLM<br/>e.g. Gemini]
    G -->|structured tagged response| F
    F -->|response| E

    E -->|parsed sections| H[CopilotState<br/>summary / questions / risks /<br/>recommendations / action items]
    H --> I[Terminal Dashboard]
    H --> J[Meeting Store<br/>disk persistence]

    E -.->|optional: grounded answers| K[(ChromaDB<br/>vector search)]
```

## Components

### 1. Audio capture

`src/infrastructure/audio/mic_capture.py` wraps `sounddevice` to stream raw PCM audio from a chosen input device. On macOS, capturing **both sides** of a call (yourself and remote participants) requires routing system audio into an input device — typically a macOS Aggregate Device combining your mic with a loopback source. `MicrophoneCapture.classify_device()` detects and prefers these automatically; see [macos_zoom_setup.md](macos_zoom_setup.md) for the one-time OS setup.

### 2. Voice activity detection

`src/application/services/vad_accumulator.py` (`VadAccumulator`) buffers incoming audio chunks and decides when a "phrase" is complete — based on a silence threshold, a minimum silence duration, and a max phrase length safety cap — before handing a finished audio clip off for transcription. This avoids transcribing silence or cutting speech mid-sentence.

### 3. Faster-Whisper (local transcription)

`src/infrastructure/audio/whisper_local.py` runs [faster-whisper](https://github.com/SYSTRAN/faster-whisper) entirely on-device (CPU or CUDA) to convert each phrase into text. No audio is ever sent to a third-party API — this is the privacy boundary of the system. Model size and compute device are configurable (`--model-size`, `--device-type`).

### 4. Transcript Manager (conversation context)

`src/application/services/transcript_manager.py` (`TranscriptManager`) holds the running conversation as timestamped segments, keeps a bounded word-count window so prompts don't grow unbounded over a long call, and tracks which segments are "new" since the last copilot dispatch — that delta is what actually gets sent to the LLM on each cycle, keeping token usage proportional to speech since the last update rather than the whole call.

### 5. Copilot Engine

`src/application/services/copilot_engine.py` (`CopilotEngine`) is the orchestration core. On a fixed interval (default 20s), if there's new speech and the transcript manager confirms unsent content, it fires two concurrent LLM calls:

- **State update** — sends the prior structured state plus new transcript, asks the model to update only the affected sections (summary, discovery questions, technical risks, recommendations, action items), and merges the parsed response back into `CopilotState`.
- **Live assistance** — independently checks the same new segments for a direct question from the other party and, if found, drafts a concise spoken-length answer (`LiveAssistanceState`).

Both calls share the same transcript snapshot but write to independent state objects, so a live Q&A answer never blocks or gets overwritten by a routine summary update.

### 6. Kong AI Gateway (LLM interaction)

Rather than call a model provider's SDK directly, every prompt goes through `src/infrastructure/gateway/kong_client.py` / `kong_gateway_client.py`, which POST to a Kong AI Gateway route (`KONNECT_AI_GATEWAY_URL`). This means:

- The model backend (Gemini, or anything else Kong is configured to route to) can change without touching application code
- Auth, rate limiting, retries, and request/response logging are gateway policy, not scattered `try/except` blocks
- A direct-to-Gemini client (`gemini_direct_client.py`) exists as a fallback/dev path behind the same `ILLMGateway` interface, for local testing without a gateway in front

Kong AI Gateway is the current default, not a hard dependency — every LLM call goes through the `ILLMGateway` interface, so swapping in another AI gateway (LiteLLM, Portkey, etc.) means adding a new adapter, not rewriting application code. Broader multi-gateway support beyond the existing Kong/direct-Gemini adapters is a work in progress (see the README's Roadmap).

### 7. Response generation and parsing

The system and live-assistance prompts (defined in `copilot_engine.py`) instruct the model to respond with explicit tagged sections (`[SUMMARY]...[/SUMMARY]`, `[QUESTION]...[/QUESTION]`, etc.). `CopilotEngine._parse_sections()` and `_parse_assistance_response()` extract each section with regex. A response that fails to parse (malformed tags, or `NONE` for live assistance) leaves the previous state untouched rather than clearing the dashboard — the UI degrades gracefully instead of flickering empty.

### 8. Optional RAG via ChromaDB

`src/infrastructure/database/chroma_adapter.py` and `src/infrastructure/tools/rag_search_tool.py` let the copilot ground answers in a vector store of prior meetings, docs, or product knowledge. RAG is **disabled by default** (`DISABLE_RAG=true`) — when disabled, a `StubVectorDB` no-ops so the rest of the system runs without a Chroma instance. Enable it by setting `DISABLE_RAG=false` and pointing `chroma_db_path` / `chroma_url` at a running Chroma instance (local persistent or Docker-hosted).

### 9. Personas

`config/app/personas.yaml` defines named personas (e.g. `csm`, `se`), each with its own system prompt and an `allowed_tools` list. The FastAPI service (`src/main.py`) loads these at startup via `ConfigLoader`, so the same engine can be steered toward Customer Success or Solutions Engineering behavior without code changes.

### 10. Persistence

`src/infrastructure/persistence/meeting_store.py` (`MeetingStore`) writes each session to `meetings/<date>_<name>/` — a `meeting.json` header, `live_transcript.txt`, and the copilot's structured output. This folder is intentionally excluded from git (see `.gitignore`) since it can contain real conversation content.

## Two front doors, one core

- **`run_copilot.py`** — a synchronous, terminal-based CLI using `rich.Live` for a live dashboard. Best for solo use during an actual call.
- **`src/main.py`** — an async FastAPI service exposing REST endpoints and a WebSocket audio stream, intended as the backend for a future desktop/web client.

Both sit on top of the same `CopilotEngine` / `TranscriptManager` core — they differ only in how audio comes in and how output is rendered.
