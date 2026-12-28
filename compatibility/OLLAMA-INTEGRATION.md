# LAZY 5.5 — isolated Ollama integration check

This test is confined to the compatibility-testing branch and a disposable GitHub-hosted Windows runner.

## Pinned runtime and models

- Ollama Windows x64: 0.40.26
- Ollama archive SHA-256: 29af00634c3e9122d0c48bc4973b96b5a1fd62ce359b0a25043c36c522bfc891
- Text model: qwen2.5:3b
- Vision model: qwen2.5vl:3b
- Python: 3.14.11 x64
- Python dependencies: compatibility/requirements-python314.txt

The workflow verifies the Ollama archive digest and server version before pulling either model. It then exercises LAZY's real chat and screen-analysis API routes against the local Ollama server. The screen capture function is replaced with a generated test image; no real desktop is captured.

The models are downloaded only to the ephemeral CI runner. No model or runtime binaries are committed, uploaded as artifacts, or published in either repository.

## Scope and limitations

A successful run demonstrates the pinned Ollama release and configured Qwen models can serve LAZY's HTTP chat and vision requests in the hosted Windows environment. It does not prove GPU performance, physical microphone/speaker operation, offline installation on a user's PC, or redistribution rights. Those remain separate gates.

The Ollama and model candidates remain HOLD until all required checks are complete and the repository owner approves any production replacement.
