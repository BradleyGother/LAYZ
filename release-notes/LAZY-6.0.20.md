# LAZY 6.0.20 — Public Preview

- Adds separate Always-on Voice Chat, Echo Cancellation and Noise Suppression slide switches with red OFF/green ON tracks and blue slider knobs.
- Echo cancellation and noise suppression can be enabled independently.
- Supports all four filter combinations, including direct microphone input to Vosk with both filters disabled.
- Changing either filter while listening safely restarts the local microphone pipeline and discards the unfinished phrase to avoid mixing modes.
- Keeps microphone processing local/offline, uses bounded temporary audio queues, and saves no audio recordings.
- Preserves the existing Vosk model, three-second silence handoff, and pinned supporting-software versions.
- Real Windows microphone acceptance testing is still required; this is a public test preview.
