# LAZY Desktop Assistant 5.4

LAZY 5.4 keeps the 5.3 local desktop preview and bounded controls, and adds an offline Python voice engine.

## Requirements
- Windows 10/11 and Python 3.10+
- Ollama running locally
- Models: \`qwen2.5:3b\` and \`qwen2.5vl:3b\`
- A microphone and speakers/headphones

## Install
1. Extract this folder.
2. Run \`install_windows.bat\`. It installs dependencies and downloads the small Vosk English speech model (about 40 MB).
3. Confirm model names in \`.env\` match \`ollama list\`.
4. Run \`run_windows.bat\`.
5. Open http://127.0.0.1:8765.

LAZY now stops its local server and voice activity when you close its browser tab. You can also use **Close LAZY** in the page. The Windows Command Prompt launcher exits automatically when the service stops; it no longer waits at a `pause` prompt.

## Upgrade an existing 5.4 installation once
If LAZY 5.4 is already installed, you do not need a new ZIP or a reinstall:
1. Stop LAZY in its black Command Prompt window with **Ctrl+C**.
2. Save `enable_updates_windows.bat` into the existing `lazy\\v5.4` folder (the same folder that contains `app.py` and `run_windows.bat`).
3. Double-click `enable_updates_windows.bat` and follow the prompt.
4. Double-click `run_windows.bat` to start LAZY. The **Check for updates** controls will now be in the application.

This one-time setup replaces only `app.py` and adds `update_manager.py`. It makes a backup under `.lazy_update\\bootstrap_backup`. Keep `.env`, `.venv`, and `models` as they are.

## In-app updates
- Use **Check for updates** in the LAZY window to check the official LAZY 5.4 update manifest on GitHub.
- If an update is available, choose **Install update & restart**. LAZY downloads only explicitly allowlisted application source files, verifies their Git blob checksums, installs them after the current server exits, and restarts using `run_windows.bat`.
- The updater does not replace `.env`, `.venv`, `models`, or personal data. It does not install dependency changes automatically; if a future release changes requirements, the release notes will say so and a separate dependency step may be needed.
- The updater currently supports Windows 10/11 and requires an internet connection for the update check/download. LAZY's normal chat and voice features remain local.

## Voice features
- Press the microphone button beside the chat message box to dictate; press it again to stop listening.
- Vosk performs speech recognition locally and places the recognized words in the message box so you can review or edit them before pressing **Send**.
- Typed and dictated messages use the same **Send** button.
- LAZY speaks replies through the Windows installed speech voice using pyttsx3. Closing LAZY stops active speech and microphone capture.
- **Voice replies: on/off** controls spoken responses.
- Voice is push-to-talk, not an always-on wake-word listener. No audio is uploaded to a cloud speech service.
- If Windows blocks microphone access, enable microphone access for desktop apps in Windows Privacy settings.

## Desktop features
- Screen preview starts only when the user presses **Start screen preview**.
- Preview refreshes locally in the browser and is not automatically sent to the model.
- Clicking the preview clicks the corresponding desktop position.
- Text can be typed into the focused application.
- Only Notepad, Calculator, File Explorer, and Paint are on the launch allowlist.
- **Capture and analyse screen** sends one screenshot to the configured local vision model.
- PyAutoGUI emergency fail-safe remains enabled: move the mouse to the upper-left screen corner to abort a PyAutoGUI action.

## Safety and privacy
- Server binds to \`127.0.0.1\`; do not expose it to the internet or a LAN.
- No arbitrary shell commands, arbitrary executable paths, file crawling, credential harvesting, or API-key discovery.
- Screen capture is not stored. A screenshot is sent to Ollama only when explicitly requested.
- Microphone audio is processed locally by Vosk and is not stored by LAZY.
- Avoid screen analysis while passwords, banking details, private messages, or other sensitive information are visible.
- Desktop actions remain user-directed; autonomous AI desktop execution is not enabled.

## Tests
\`\`\`powershell
.\.venv\Scripts\python.exe -m pytest -q
\`\`\`

## License
MIT.
