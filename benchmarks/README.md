# Reproducibility artifacts

- demo_result.json, verification.json: historical original v0.1.0 smoke test.
- [baseline-v0.2.0/](baseline-v0.2.0/): genuine deterministic 90-scenario run in the build environment. Every defined check passed; no inference model used. The output includes plan, cases, raw observations, summary and self-contained HTML. The SQLite runtime store is not committed.
- [lenovo-2026-12-30/](lenovo-2026-12-30/): actual local Qwen 3.5 0.8B and 4B model comparison, with deterministic reference. Preview and full results, exact uploaded observations and summary, reconstructed fingerprint-matching fixtures, generated reports and checksums. New local runs are generated in ignored benchmark-results/; review before publishing chosen synthetic artifacts.

All results are fixture-specific, not clinical or production validation.
