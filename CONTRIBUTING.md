# Contributing

Thanks for considering a contribution to Meeting Copilot. This project is small and the workflow is intentionally lightweight.

## Getting set up

```bash
git clone https://github.com/draj8123/meeting-copilot.git
cd meeting-copilot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill in `.env` with a Kong AI Gateway URL and key (or point it at any OpenAI-compatible chat completions endpoint for local testing).

## Project layout

The codebase follows a rough hexagonal/clean-architecture split under `src/`:

- `src/domain/` — entities and pure business logic, no framework dependencies
- `src/application/` — use cases and service orchestration, defined against interfaces
- `src/infrastructure/` — concrete adapters (Whisper, Kong, ChromaDB, Redis, audio I/O)
- `src/presentation/` — FastAPI routers, WebSocket endpoints, and the dependency container

`run_copilot.py` is a separate, synchronous CLI entry point that reuses the same application-layer services.

When adding a new capability, prefer adding an interface in `application/interfaces/` and an adapter in `infrastructure/` over reaching into a concrete class directly — that's what keeps `src/domain` and `src/application` testable without spinning up real infrastructure.

## Before opening a PR

1. Run the test suite: `make test` (or `python3 -m unittest discover -s tests`)
2. Lint for unused imports/dead code: `ruff check .` (install with `pip install ruff` if you don't have it)
3. Keep changes focused — one logical change per PR makes review much faster
4. If you're adding a new persona or tool, update `config/app/personas.yaml` / `config/app/config.yaml` and mention it in the PR description

## Reporting issues

Open a GitHub issue with:
- What you expected to happen
- What actually happened
- Your OS, Python version, and whether you're using the CLI (`run_copilot.py`) or the FastAPI backend

Please don't include real meeting transcripts, audio, or customer names in issues or PRs — this repo's `.gitignore` excludes the local `meetings/` folder for exactly that reason.

## Code style

No enforced formatter yet — match the existing style in the file you're editing (this is a small codebase; consistency matters more than any particular style guide). Type hints are encouraged on new code, especially in `application/` and `domain/`.
