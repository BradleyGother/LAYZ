# LAZY 6.0 — Autonomous Voice-Controlled Desktop Assistant

> Development build. This is not yet a production release. LAZY 5.4.1 remains separate and unchanged.

LAZY 6.0 is a local-first Windows assistant prototype. It accepts offline voice dictation, observes the current desktop through the local vision model, and can perform a bounded sequence of desktop actions with a fresh screenshot between actions.

## Current prototype

- Offline push-to-talk voice recognition through Vosk; recognised tasks are started after dictation is finished.
- Spoken task completion/status feedback through the Windows speech engine, with a Voice replies toggle.
- Local screen capture and Qwen vision planning through Ollama.
- Mouse clicks, typing, a limited keyboard/shortcut set, scrolling, short waits and a small approved application launch list.
- Observe → plan one action → act → capture again, up to 18 actions per task.
- Stop button and Escape key in the browser UI; spoken "stop", "stop lazy", "stop task", "cancel", or "cancel task" can interrupt a task when the microphone is active and Vosk recognises the phrase.
- API binds only to 127.0.0.1.
- PyAutoGUI emergency fail-safe remains enabled (move the mouse to the upper-left corner to abort a PyAutoGUI action).

## Install on Windows for testing

1. Make sure Ollama is installed and running locally, with qwen2.5vl:3b available.
2. Run install_windows.bat. This creates a dedicated .venv, installs LAZY 6.0 requirements and downloads the Vosk offline English speech model.
3. Run run_windows.bat.
4. Open http://127.0.0.1:8766.
5. Select Dictate task, speak a simple task such as "open Notepad", then select Finish dictation. LAZY recognises the task and starts it. Use STOP or Escape to request a stop.

The version uses port 8766, separate from LAZY 5.4's port 8765. Keep this development build in its own folder.

## Important limitations

- This is an early development prototype, not a finished general-purpose PC operator.
- Notepad, Calculator, File Explorer and Paint have direct launch entries. A small exact-name allowlist of common applications (Chrome, Edge, Firefox, VS Code, Word, Excel and PowerPoint) can be searched through the Windows Start menu. Arbitrary search terms and unlisted applications are rejected; this avoids relying on a bypassable blocklist for system utilities.
- Desktop actions are limited and validated. LAZY does not execute arbitrary shell commands or scripts.
- The model is instructed not to perform consequential actions such as deleting, sending, purchasing or installing. The keyboard allowlist also excludes Delete, paste and save shortcuts. Form submission, file saving, deletion, installation and other consequential actions must remain manual until an explicit confirmation workflow is implemented.
- Voice recognition is push-to-talk, not an always-on wake-word listener. Audio is processed locally.
- Screen capture is used during an active task and can be refreshed manually in the UI. It is not a hidden background recorder.
- Stop is checked between model planning and desktop actions. If local model inference is in progress, the UI may take time to report the stopped state; no new action is issued after the pending inference returns.
- A real Windows desktop acceptance test is still required. GitHub-hosted CI cannot prove the actual microphone, speakers, Ollama installation, GPU backend, display scaling or desktop behaviour on the user's PC.

## Safety and privacy

- Keep the service bound to localhost; do not expose it to a LAN or the internet.
- Do not use desktop-control mode while passwords, payment details or other sensitive information are visible.
- Never ask LAZY to type or disclose credentials.
- Review the desktop while LAZY is operating. Stop it if it behaves unexpectedly.

## Tests

Run from this directory:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

GitHub Actions runs Python compilation and automated unit/API tests on Windows for this development branch.

## Development status

- [x] Separate LAZY 6.0 version folder and launchers.
- [x] Offline voice dictation and task submission.
- [x] Vision-guided, bounded action loop.
- [x] Local-only API and stop controls.
- [x] Unit and API test suite plus Windows CI workflow.
- [ ] Validate the full flow against a real Ollama/Qwen install and Windows desktop.
- [ ] Improve stop responsiveness during model inference.
- [ ] Add broader safe application launching and richer UI navigation.
- [ ] Run real-PC acceptance tests before any release.
