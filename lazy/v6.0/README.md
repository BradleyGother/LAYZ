# LAZY 6.0 — Autonomous Voice-Controlled Desktop Assistant

> Development version. Not a production release and not yet an installable replacement for LAZY 5.4.1.

LAZY 6.0 is being developed in its own version directory. LAZY 5.4.1 remains the stable, unchanged release.

## Product goal

Build a local-first Windows AI assistant that can understand spoken requests, observe the desktop while desktop-control mode is enabled, and carry out user-directed multi-step tasks using visual feedback.

## Planned capabilities

- Voice-led task requests and spoken status updates.
- Explicit desktop-control mode with a visible active state.
- Continuous screen observation only while desktop-control mode is active; pause and stop controls.
- Local vision-model interpretation of the current desktop.
- Mouse movement, clicks, scrolling, keyboard input and shortcuts.
- Launching approved applications and navigating their interfaces.
- Closed-loop execution: observe, plan, act, verify, and recover or ask for clarification.
- Immediate voice stop command and a keyboard emergency stop.
- Confirmation gates for consequential actions such as deleting data, installing software, purchasing items, or sending messages.
- Local-only processing by default, with no hidden recording or unattended microphone capture.

## Development principles

1. Keep all LAZY 6.0 code and launchers under this directory. Never overwrite lazy/v5.4.
2. Preserve the current known-good dependency and model baseline until alternatives pass compatibility testing.
3. Prefer existing dependencies first. Any proposed supporting-software or model version change must pass the project's compatibility gate before it can be adopted.
4. Keep desktop-control endpoints local-only and validate every action.
5. Do not execute arbitrary shell commands or arbitrary model-generated code.
6. Test components in isolation, then run end-to-end Windows tests before considering a release.
7. Keep a clear rollback path to LAZY 5.4.1.

## Planned milestones

- [ ] M0 — Version skeleton, architecture and safety requirements.
- [ ] M1 — Port the stable chat, voice and local API foundation into this version.
- [ ] M2 — Desktop-control session manager, pause/stop controls and emergency stop.
- [ ] M3 — Vision-guided action planning and bounded keyboard/mouse actions.
- [ ] M4 — Multi-step task execution with verification, interruption and recovery.
- [ ] M5 — Windows automated tests and real-PC acceptance testing.
- [ ] M6 — Package, document and release only after compatibility and safety checks pass.

## Current status

Only the LAZY 6.0 development skeleton and plan are present. The autonomous agent is not implemented yet. Do not use this directory as an installer until the required milestones and tests are complete.
