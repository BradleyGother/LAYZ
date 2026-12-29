# LAZY 6.0.17 — Public Preview

- Fixes a local voice feedback loop where short Vosk echo fragments such as repeated “the” could interrupt LAZY's own speech.
- Discards trailing cleaned playback audio and resets Vosk after normal text-to-speech playback.
- Preserves genuine user barge-in, including short controls such as “stop” and “wait”.
- Shows explicit Listening, Processing and Speaking states instead of leaving the response timer at zero.
- Keeps speech recognition, echo cancellation and noise filtering local/offline.
- Keeps temporary audio buffers bounded and clears them when appropriate; no persistent audio recordings are introduced.
- Does not upgrade Vosk, Ollama, Qwen or other existing supporting software. Existing pinned audio dependencies are unchanged.
- Public testing preview only. Real-PC microphone/speaker acceptance testing is still required.
