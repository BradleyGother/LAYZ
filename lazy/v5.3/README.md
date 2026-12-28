# LAZY Desktop Assistant 5.3

LAZY 5.3 adds opt-in local screen preview, limited mouse and keyboard controls, an application allowlist, and one-shot screen analysis using a local Ollama vision model.

## Requirements
- Windows 10/11
- Python 3.10+
- Ollama running locally
- Models: `qwen2.5:3b` and `qwen2.5vl:3b`

Pull the models if needed:
```powershell
ollama pull qwen2.5:3b
ollama pull qwen2.5vl:3b
```

## Install
1. Extract this folder.
2. Run `install_windows.bat`.
3. Check `.env` and confirm the model names match `ollama list`.
4. Run `run_windows.bat`.
5. Open http://127.0.0.1:8765.

## Included desktop features
- Screen preview starts only when the user presses **Start screen preview**.
- Preview refreshes locally in the browser; it is not automatically sent to the model.
- The user can click a location in the preview to click the corresponding desktop position.
- Text can be typed into the currently focused application.
- Only Notepad, Calculator, File Explorer, and Paint are on the launch allowlist.
- **Capture and analyse screen** sends one screenshot to the configured local vision model.
- PyAutoGUI's emergency fail-safe remains enabled: move the mouse to the upper-left screen corner to abort a PyAutoGUI action.

## Safety and privacy
- The server binds to `127.0.0.1`; do not change this to a public interface.
- Do not expose this service to the internet or a LAN. This initial release does not include user authentication.
- No arbitrary shell commands, arbitrary executable paths, file crawling, credential harvesting, or API-key discovery are implemented.
- Screen capture is not stored by LAZY. The browser preview remains on the local machine. A screenshot is sent to Ollama only when the user explicitly asks LAZY to analyse the screen.
- Do not use screen analysis while passwords, banking details, private messages, or other sensitive information are visible.
- Desktop control is currently direct user control from the local LAZY interface; autonomous AI execution of desktop actions is not enabled in this release.

## Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## License
MIT.
