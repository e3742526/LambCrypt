# Agent instructions

Start with [README.md](README.md) and applicable component rules.

## Finding and updating records

- Consult [MODIFICATIONS.md](MODIFICATIONS.md) and [BUGLOG.md](BUGLOG.md). Check fork boundaries in [UPSTREAM.md](UPSTREAM.md). Separate automated checks from signed host and device verification.
- For historical evidence, start with [patch-logs](docs/patch-logs). Retrieve individual records only for a review, a regression or a missing source.
- Before archiving, link unresolved items and closure criteria to the source path and revision. In handoffs, list changed paths, check results, skips and remaining risks.

## Sensitive data, PII, and `.gitignore`

- Whenever sensitive data or personally identifiable information (PII) is
  involved — including real names, personal or family emails, phone numbers,
  addresses, credentials, signing profiles or certificates, device IDs, local
  machine paths, private logs, exports, or audit reports — keep it out of
  tracked files.
- Ensure repository-owned `.gitignore` rules cover those paths **before**
  creating, writing, or staging any such file, and verify both ignore
  matching (`git check-ignore -q --no-index -- <path>`) and index absence
  (`git ls-files -ci --exclude-standard` returns nothing unintended).
- Use synthetic examples (`example.com`, `555-01xx`, `192.0.2.x`) in tracked
  code, tests, fixtures, and documentation.
