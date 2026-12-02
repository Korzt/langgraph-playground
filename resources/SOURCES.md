# Sources

## RAG document

**Congressional Budget Office, *The Budget and Economic Outlook: 2026 to 2036*,
February 2026.** Publication page: <https://www.cbo.gov/publication/61882>

A work of the US federal government, so in the public domain (17 U.S.C. § 105).

Save the full report (not the executive summary or slides) as
`resources/cbo-budget-and-economic-outlook.pdf`, the path the RAG agent reads by default
(`RAG_DOCUMENT` overrides it). cbo.gov refuses scripted downloads, so download it from the
publication page in a browser.

The eval dataset (`evals/rag/questions.jsonl`) is written against this edition. Its
SHA-256 is recorded in `.chroma/fingerprint.json` when ingested; record it here too once
the file is committed:

- SHA-256: _to be filled in_
