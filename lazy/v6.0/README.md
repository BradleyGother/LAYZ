# LAZY 6.0 — Conversational Voice Assistant and Desktop Operator

> Development build. This is not yet a production release. LAZY 5.4.1 remains separate and unchanged.

LAZY 6.0 is a local-first Windows assistant prototype with two deliberately separate modes: a conversational chat and an explicitly started desktop task runner.

## Current prototype

- **Conversation:** type or dictate naturally and receive a response from the local Ollama chat model (default `qwen2.5:3b`).
- Conversation history is held in the browser for the current page session and sent to the local chat endpoint as context.
- Voice dictation is submitted as a chat message. Finishing dictation does not start a desktop task.
- **Task handoff:** each user chat message has an "Add this message to task" action. It copies the selected text into the separate task box for review.
- Desktop control runs only after the user explicitly presses **Start task**. The STOP button and Escape request a stop.
- Spoken chat replies and task feedback use the Windows speech engine, with a Voice replies toggle.
- Local screen capture and Qwen vision planning through Ollama (default `qwen2.5vl:3b`).
- Mouse clicks, typing, a limited keyboard/shortcut set, scrolling, short waits and a small approved application launch list.
- Observe → plan one action → act → capture again, up to 18 actions per task.
- API binds only to 127.0.0.1.
- PyAutoGUI emergency fail-safe remains enabled (move the mouse to the upper-left corner to abort a PyAutoGUI action).

## Install on Windows for testing

1. Make sure Ollama is installed and running locally with both `qwen2.5:3b` and `qwen2.5vl:3b` available.
2. Run `install_windows.bat`. This creates a dedicated `.venv`, installs LAZY 6.0 requirements and downloads the Vosk offline English speech model.
3. Run `run_windows.bat`.

For normal application updates, use **Check for updates** in the LAZY webpage. If a newer approved application version is available, select **Install update & restart**; LAZY downloads and verifies the manifest-listed files, closes, applies the update and restarts. The updater preserves `.venv`, the local `models` folder, `.env` and log files, and keeps backups of replaced files under `.lazy_update`. It does not install or upgrade Python packages or supporting software, or download models; dependency and supporting-software changes must be reviewed separately. `update_windows.bat` remains available as a manual recovery/bootstrap route.
4. Open `http://127.0.0.1:8766`.
5. Start by typing or dictating a normal chat message. To request desktop control, choose **Add this message to task**, review the task box, then press **Start task**.

The version uses port 8766, separate from LAZY 5.4's port 8765. Keep this development build in its own folder. Set `CHAT_MODEL` or `VISION_MODEL` environment variables to override the respective Ollama model names.

## Important limitations

- This is an early development prototype, not a finished general-purpose PC operator.
- Conversation history is currently kept in browser memory only; refreshing the page starts a new conversation.
- The local chat model is separate from ChatGPT and does not connect to this ChatGPT account or its conversations.
- Notepad, Calculator, File Explorer and Paint have direct launch entries. A small exact-name allowlist of common applications (Chrome, Edge, Firefox, VS Code, Word, Excel and PowerPoint) can be searched through the Windows Start menu. Arbitrary search terms and unlisted applications are rejected; this avoids relying on a bypassable blocklist for system utilities.
- Desktop actions are limited and validated. LAZY does not execute arbitrary shell commands or scripts.
- The model is instructed not to perform consequential actions such as deleting, sending, purchasing or installing. The keyboard allowlist also excludes Delete, paste and save shortcuts. Form submission, file saving, deletion, installation and other consequential actions must remain manual until an explicit confirmation workflow is implemented.
- Voice recognition is push-to-talk, not an always-on wake-word listener. Audio is processed locally.
- Screen capture is used during an active task and can be refreshed manually. It is not a hidden background recorder.
- Stop is checked between model planning and desktop actions. If local model inference is in progress, the UI may take time to report the stopped state; no new action is issued after the pending inference returns.
- A real Windows desktop acceptance test is still required. GitHub-hosted CI cannot prove the actual microphone, speakers, Ollama installation, GPU backend, display scaling or desktop behaviour on the user's PC.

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

GitHub Actions runs Python compilation and automated unit/API tests on Windows for this development branch.

## Development status

- [x] Separate LAZY 6.0 version folder and launchers.
- [x] Offline voice dictation.
- [x] Conversational chat endpoint and separate chat/task UI.
- [x] Explicit task handoff and Start/Stop controls.
- [x] Vision-guided, bounded action loop.
- [x] Local-only API and stop controls.
- [x] Unit and API test suite plus Windows CI workflow.
- [ ] Validate chat responses against the real local Ollama model on Windows.
- [ ] Validate the full voice and desktop flow against the real Windows desktop.
- [ ] Improve stop responsiveness during model inference.
- [ ] Run real-PC acceptance tests before any release.
