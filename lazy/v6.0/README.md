# LAZY 6.0.21 — Public Preview

> Public testing preview. This is not yet a production release. LAZY 5.4.1 remains available separately as the legacy rollback version.

LAZY 6.0.21 is a local-first Windows assistant with two deliberately separate modes: conversational chat and an explicitly started desktop task runner.

## Current preview features

- **6.0.21 voice refinements:** aligns the three voice switches in a left-hand column with their descriptions beside them, places Voice commands above the Voice state / response timer, and removes only Vosk duplicate words whose timing spans substantially overlap. Genuine repeated words with separate timestamps are preserved; if word timing metadata is unavailable, the original transcript is left unchanged.

- **Conversation:** type, dictate, or enable the optional always-on microphone to talk naturally with the local Ollama chat model (default `qwen2.5:3b`).
- Conversation history is held in the browser for the current page session and sent to the local chat endpoint as context.
- Voice dictation is submitted as a chat message. Finishing dictation does not start a desktop task.
- Optional always-on voice chat uses Windows WASAPI speaker-loopback echo cancellation (Echoff/WebRTC), local Hush background-speaker/noise suppression, streaming 48-to-16 kHz resampling, and the existing local Vosk recognizer. LAZY remains listening while its TTS speaks, removes its own speaker signal, and stops speaking as soon as your voice is detected. It waits for 3 seconds of silence before sending your utterance; say “carry on” to resume the unspoken part or “stop” / “be quiet” to discard it.
- The always-on voice panel has separate slide switches for the microphone, echo cancellation and noise suppression. Each audio filter can be enabled independently; switching both filters off uses a direct microphone-to-Vosk path. Changing either filter while listening restarts the local microphone pipeline and discards the unfinished phrase so two processing modes are never mixed.
- During an active utterance, the Vosk speech-activity signal refreshes the 3-second reply countdown at most every 350 ms, so long sentences are not cut off while you are still speaking. “Carry on” resumes from the last SAPI5 word boundary; the currently spoken word may be repeated if you interrupted halfway through it.
- Hush is foreground-speech enhancement, not enrolled-speaker biometric verification. It is designed to suppress background speakers and noise, but cannot guarantee perfect isolation of one specific person's voice in every room.
- Voice commands operate recording, task start/stop, screen preview, diagnostics expand/copy/paste, update checks/installation, message sending, and voice-reply controls. Update installation still asks for confirmation.
- **Task handoff:** each user chat message has an "Add this message to task" action. It copies the selected text into the separate task box for review.
- Desktop control runs only after the user explicitly presses **Start task**. The STOP button and Escape request a stop.
- Spoken chat replies and task feedback use the Windows speech engine, with a Voice replies toggle. Barge-in stores only the current text cursor for the interrupted reply, never the spoken audio.
- Local screen capture and Qwen vision planning through Ollama (default `qwen2.5vl:3b`).
- Mouse clicks, typing, a limited keyboard/shortcut set, scrolling, short waits, Windows Start-menu application discovery and direct existing EXE launching.
- Observe → plan one action → act → capture again, up to 18 actions per task.
- API binds only to 127.0.0.1.
- PyAutoGUI emergency fail-safe remains enabled (move the mouse to the upper-left corner to abort a PyAutoGUI action).

## Install on Windows

1. Install Python 3.12 (64-bit) and Ollama.
2. Start Ollama and make sure both `qwen2.5:3b` and `qwen2.5vl:3b` are available. Model downloads are separate and can be large.
3. Extract this ZIP into its own folder. Do not install over LAZY 5.4.1 or another LAZY version.
4. Run `install_windows.bat`. This creates a dedicated `.venv`, installs the pinned LAZY 6.0 dependencies and downloads two Vosk US English models: the preferred intermediate `vosk-model-en-us-0.22-lgraph` (about 128 MB) and the small fallback `vosk-model-small-en-us-0.15` (about 40 MB).
5. Run `run_windows.bat`.
6. Open `http://127.0.0.1:8766`.

Vosk model downloads use the official Vosk host during installation only. Once installed, microphone audio is processed on the local PC; speech recognition does not use a cloud service or send audio off-device. The intermediate model is selected when present; the small model is used automatically if the intermediate model is missing or invalid. The existing small model is not replaced by the intermediate model. The local audio stack also installs Echoff/WebRTC AEC, Hush (bundled 16 kHz model), LiveKit APM, PyAudioWPatch and soxr. These packages are free/open source and run locally. The in-app update path installs missing pinned audio packages on first use after a pip dry-run; it refuses to replace or upgrade an already-installed package.

LAZY 6.0 uses port 8766, separate from LAZY 5.4.1's port 8765. Set `CHAT_MODEL` or `VISION_MODEL` environment variables to override the respective Ollama model names. Set `VOSK_MODEL_PATH` only if you deliberately want to select a different local Vosk model directory.

For normal application updates, use **Check for updates** in the LAZY webpage. Updating from 6.0.15 replaces only the allowlisted LAZY application files; when you first enable always-on voice, the local audio packages are installed if missing, after a dry-run that rejects any plan to change existing dependencies. Chrome web-search tasks type only the requested search terms into Chrome's address bar; they do not type a Google URL. The 6.0.9 update already installed or verified the preferred Vosk intermediate US English model. This is a one-time model download during the update; all speech recognition remains local/offline afterward. The existing small Vosk model is retained as a fallback. The 6.0.15 update asks before removing older messages from the local model context when chat limits are reached; the visible conversation remains in the chat window. The updater preserves `.venv`, Ollama and Qwen models, `.env` and log files, and keeps backups of replaced application files under `.lazy_update`. No existing Python package is upgraded by the new voice setup.

## Important limitations — read before use

- This is an early public preview, not a finished general-purpose PC operator.
- Conversation history is currently kept in browser memory only; refreshing the page starts a new conversation.
- The local chat model is separate from ChatGPT and does not connect to any ChatGPT account or conversations.
- Installed applications can be searched by name through the Windows Start menu, and an existing `.exe` can be launched by full path. Arbitrary shell commands and scripts are not executed.
- Desktop actions are limited and validated. LAZY does not execute arbitrary shell commands or scripts.
- The model is instructed not to perform consequential actions such as deleting, sending, purchasing or installing. The keyboard allowlist excludes Delete and save shortcuts. Clipboard paste is available only as an explicit local Ctrl+V voice command. Form submission, file saving, deletion, installation and other consequential actions must remain manual until an explicit confirmation workflow is implemented.
- Voice recognition supports push-to-talk and optional always-on listening. Always-on mode has no wake word; it processes short frames locally while enabled. Echoff's AEC capture queues are capped at 0.5 seconds, the post-AEC/Hush queue at 120 ms, and push-to-talk buffering at 0.6 seconds. Only short mono microphone frames enter the bounded speech queue; AEC-cleaned frames are used when echo cancellation is enabled, while the direct-microphone mode bypasses AEC. Raw microphone and speaker-reference frames are discarded after each AEC callback. No WAV recordings or audio cache files are written. The Hush model keeps a small fixed inference state, not a recording. Stopping the listener closes Hush, clears its pending input and empties the audio queues.
- Screen capture is used during an active task and can be refreshed manually. It is not a hidden background recorder.
- Stop is checked between model planning and desktop actions. If local model inference is in progress, the UI may take time to report the stopped state; no new action is issued after the pending inference returns.
- **Real Windows audio acceptance testing is still outstanding.** Echoff and the Hush Python wrapper are alpha-stage components. GitHub-hosted CI cannot prove the actual microphone/speaker endpoint pairing, echo suppression quality, background-speaker suppression or barge-in latency on an individual PC. Test with the speakers on, your voice interrupting LAZY, and another speaker/background noise before relying on it.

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
