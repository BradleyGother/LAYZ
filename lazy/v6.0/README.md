# LAZY 6.0.15 — Public Preview

> Public testing preview. This is not yet a production release. LAZY 5.4.1 remains available separately as the legacy rollback version.

LAZY 6.0.15 is a local-first Windows assistant with two deliberately separate modes: conversational chat and an explicitly started desktop task runner.

## Current preview features

- **Conversation:** type, dictate, or enable the optional always-on microphone to talk naturally with the local Ollama chat model (default `qwen2.5:3b`).
- Conversation history is held in the browser for the current page session and sent to the local chat endpoint as context.
- Voice dictation is submitted as a chat message. Finishing dictation does not start a desktop task.
- Optional always-on listening uses the installed local Vosk model, keeps only recognised text events, and discards temporary microphone buffers; it does not save audio recordings. It relies on Vosk's normal speech endpoint detection and does not force-finalise partial speech after an arbitrary timeout. It displays a visible 3, 2, 1, 0 countdown before sending the combined utterance to chat; any newly recognised speech resets the countdown to 3.
- Voice commands operate recording, task start/stop, screen preview, diagnostics expand/copy/paste, update checks/installation, message sending, and voice-reply controls. Update installation still asks for confirmation.
- **Task handoff:** each user chat message has an "Add this message to task" action. It copies the selected text into the separate task box for review.
- Desktop control runs only after the user explicitly presses **Start task**. The STOP button and Escape request a stop.
- Spoken chat replies and task feedback use the Windows speech engine, with a Voice replies toggle.
- Local screen capture and Qwen vision planning through Ollama (default `qwen2.5vl:3b`).
- Mouse clicks, typing, a limited keyboard/shortcut set, scrolling, short waits, Windows Start-menu application discovery and direct existing EXE launching.
- Observe → plan one action → act → capture again, up to 18 actions per task.
- API binds only to 127.0.0.1.
- PyAutoGUI emergency fail-safe remains enabled (move the mouse to the upper-left corner to abort a PyAutoGUI action).

## Install on Windows

1. Install Python 3.12 (64-bit) and Ollama.
2. Start Ollama and make sure both `qwen2.5:3b` and `qwen2.5vl:3b` are available. Model downloads are separate and can be large.
3. Extract this ZIP into its own folder. Do not install over LAZY 5.4.1 or another LAZY version.
4. Run `install_windows.bat`. This creates a dedicated `.venv`, installs the pinned LAZY 6.0 dependency ranges and downloads two Vosk US English models: the preferred intermediate `vosk-model-en-us-0.22-lgraph` (about 128 MB) and the small fallback `vosk-model-small-en-us-0.15` (about 40 MB).
5. Run `run_windows.bat`.
6. Open `http://127.0.0.1:8766`.

Vosk model downloads use the official Vosk host during installation only. Once installed, microphone audio is processed on the local PC; speech recognition does not use a cloud service or send audio off-device. The intermediate model is selected when present; the small model is used automatically if the intermediate model is missing or invalid. The existing small model is not replaced by the intermediate model.

LAZY 6.0 uses port 8766, separate from LAZY 5.4.1's port 8765. Set `CHAT_MODEL` or `VISION_MODEL` environment variables to override the respective Ollama model names. Set `VOSK_MODEL_PATH` only if you deliberately want to select a different local Vosk model directory.

For normal application updates, use **Check for updates** in the LAZY webpage. For 6.0.15, Chrome web-search tasks type only the requested search terms into Chrome's address bar; they do not type a Google URL. The 6.0.9 update already installed or verified the preferred Vosk intermediate US English model. This is a one-time model download during the update; all speech recognition remains local/offline afterward. The existing small Vosk model is retained as a fallback. The 6.0.15 update asks before removing older messages from the local model context when chat limits are reached; the visible conversation remains in the chat window. The updater preserves `.venv`, Ollama and Qwen models, `.env` and log files, and keeps backups of replaced application files under `.lazy_update`. It does not install or upgrade Python packages, Ollama, Qwen models, or other supporting software.

## Important limitations — read before use

- This is an early public preview, not a finished general-purpose PC operator.
- Conversation history is currently kept in browser memory only; refreshing the page starts a new conversation.
- The local chat model is separate from ChatGPT and does not connect to any ChatGPT account or conversations.
- Installed applications can be searched by name through the Windows Start menu, and an existing `.exe` can be launched by full path. Arbitrary shell commands and scripts are not executed.
- Desktop actions are limited and validated. LAZY does not execute arbitrary shell commands or scripts.
- The model is instructed not to perform consequential actions such as deleting, sending, purchasing or installing. The keyboard allowlist excludes Delete and save shortcuts. Clipboard paste is available only as an explicit local Ctrl+V voice command. Form submission, file saving, deletion, installation and other consequential actions must remain manual until an explicit confirmation workflow is implemented.
- Voice recognition supports push-to-talk and optional always-on listening. Always-on mode has no wake word; it continuously transcribes locally while enabled. A visible 3, 2, 1, 0 countdown shows when the reply is due and resets to 3 whenever more speech is recognised. Audio buffers are temporary in-memory data only and are not written to disk.
- Screen capture is used during an active task and can be refreshed manually. It is not a hidden background recorder.
- Stop is checked between model planning and desktop actions. If local model inference is in progress, the UI may take time to report the stopped state; no new action is issued after the pending inference returns.
- **Real Windows desktop acceptance testing is still outstanding.** GitHub-hosted CI cannot prove the actual microphone, speakers, Ollama installation, GPU backend, display scaling or desktop behaviour on an individual PC. Test desktop actions with supervision before relying on them.

## Safety and privacy

- Keep the service bound to localhost; do not expose it to a LAN or the internet.
- Do not use desktop-control mode while passwords, payment details or other sensitive information are visible.
- Never ask LAZY to type or disclose credentials.
- Review the desktop while LAZY is operating. Stop it if it behaves unexpectedly.
- Treat chat as conversation, not permission to act. Review task text before pressing Start task.

## Tests

Run from this directory:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

GitHub Actions runs Python compilation and automated unit/API tests on Windows. These automated tests do not replace real-PC acceptance testing.

## Development status

- [x] Separate LAZY 6.0 version folder and launchers.
- [x] Offline voice dictation.
- [x] Conversational chat endpoint and separate chat/task UI.
- [x] Explicit task handoff and Start/Stop controls.
- [x] Vision-guided, bounded action loop.
- [x] Local-only API and stop controls.
- [x] Unit and API test suite plus Windows CI workflow.
- [ ] Complete supervised real-PC acceptance tests for voice and desktop actions.
- [ ] Improve stop responsiveness during model inference.
