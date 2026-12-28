# Contributing benchmark results

1. Run the latest approved LAZY benchmark utility from the repository's benchmark instructions.
2. Keep the original JSON report locally. Do not upload it unchanged.
3. Create a sanitized registry JSON file using [the schema](schema/benchmark-result.schema.json) and the example baseline as a guide.
4. Give the record a unique lowercase `record_id`. Set `record_type` to `community`, `verification.level` to `community_submission`, and `verification.status` to `pending_review`.
5. Put the file in `submissions/`. Do not edit an existing record to replace someone else's measurements.
6. Open a pull request with a short description of hardware, benchmark conditions, and any unusual circumstances. Attach redacted evidence excerpts or screenshots to the PR if needed; do not include private logs in the public JSON.
7. Maintainers review the report, check that the expected backend and device were actually used, and change the verification status only when evidence supports it.

## Privacy checklist

Never include:
- Windows account names or machine names.
- Full paths under user profiles.
- Serial numbers, PNP device IDs, MAC addresses, IP addresses, or device UUIDs.
- Personal usernames, email addresses, access tokens, or environment dumps.
- Full raw logs if they contain any of the above.

You may include motherboard model, CPU/GPU model, RAM capacity, public driver versions, operating-system build, and model tags. If a field is unknown, use `null` where the schema permits; do not guess.

## Comparison checklist

For useful comparisons, use the same model tags and benchmark protocol, close other GPU-heavy applications, keep the power mode consistent, and record the number of warm-up and measured runs. Test GPUs independently where possible. Record failures and inconclusive runs too; do not relabel them as passes.

A result is not verified merely because the JSON passes automated validation. Verification requires evidence that the expected backend/device was selected and that the measured workload completed.
