# Launch Control working rules
- Read docs/spec and docs/STATUS.md before changes. Work one ticket at a time.
- Local-first, multi-project, no required network or AI. Never hardcode the owner's private project.
- Private project data, tokens, receipts and logs stay outside Git. Use synthetic fixtures.
- All project-scoped queries enforce project_id; validate inputs and revision conflicts.
- Use integer minor units, explicit date precision, transactional imports, migrations and backups.
- Never silently change deadlines, pass gates, send messages, or approve AI suggestions.
- Add tests for behavior and failure cases; run checks and report actual results.
- Ask before destructive actions, dependency additions, schema changes or commits.
- Update STATUS.md and decision log; keep scope bounded. No unrelated refactors.
