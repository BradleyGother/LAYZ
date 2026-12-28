# LAZY 5.2

A small, local-first AI chat interface for an Ollama model. This release is a clean, documented 5.2 baseline; it is **not a verified continuation of an earlier full LAZY codebase**, because the previous complete 5.1 project archive was not present in the available files. The available prior material was only a standalone browser voice-input patch.

## Features
- FastAPI backend and responsive browser chat interface.
- Connects to Ollama on your own computer.
- Optional browser speech-to-text in South African English (`en-ZA`).
- Dictation only fills the message box; you must review and press Send.
- No shell execution, desktop control, background listening, or automatic actions.
- Configurable Ollama URL, model, and conversation-history limit.

## Requirements
- Python 3.10 or newer.
- [Ollama](https://ollama.com/) installed and running.
- A model pulled locally, e.g. `ollama pull llama3.2`.

## Windows quick start
1. Extract or clone the project.
2. Open this `lazy/v5.2` folder in a terminal.
3. Run `install_windows.bat`.
4. Run `ollama pull llama3.2` once.
5. Run `run_windows.bat`.
6. Open http://127.0.0.1:8765

## macOS / Linux
```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
ollama pull llama3.2
uvicorn app:app --host 127.0.0.1 --port 8765
```

## Configuration
Copy `.env.example` to `.env` and export the variables in your shell, or set them in your environment:
- `OLLAMA_URL` (default `http://127.0.0.1:11434`)
- `OLLAMA_MODEL` (default `llama3.2`)
- `MAX_HISTORY` (default `20`)

## Tests
```sh
pip install -r requirements.txt
pip install pytest
pytest -q
```

## Security and privacy
The web server binds to `127.0.0.1` by default and is intended for local use. Chat prompts are sent to the configured Ollama endpoint. Do not expose this service to the public internet without adding authentication, TLS, rate limiting, and appropriate network controls. LAZY does not execute model-generated commands.

## License
MIT. See [LICENSE](LICENSE).
