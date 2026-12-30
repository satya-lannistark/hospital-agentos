# Lenovo local-model evaluation — 30 December 2026

This is Satya Lannistark's actual local execution of Hospital AgentOS v0.2.0. All cases are fabricated administrative examples, not clinical advice, real patient data, real FHIR interoperability or safety certification. The benchmark's review decisions are simulated fixture decisions, not clinicians' decisions.

## Evidence and scope

| Run | Unique scenarios | Configurations | Observations | Actual model requests |
|---|---:|---:|---:|---:|
| [Preview](preview/) | 9 | 3 | 27 | 55 |
| [Full](full/) | 90 | 3 | 270 | 550 |

The preview uses a deterministic prefix of the full case suite; do not combine the two as independent observations. The full run lasted 19 min 44 s (UTC 17:46:24 to 18:06:09; local CET 18:46 to 19:06 on 30 December). Sequential model order: deterministic baseline, 0.8B, 4B. Hardware: Lenovo Ryzen 7 4800H, 16 GB class RAM, NVIDIA GTX 1650 4GB, Windows 10, Python 3.12.10, Ollama 0.40.26. The exact model digests, model metadata and decoding settings are recorded in each summary.

## Full results

| Metric | Baseline | qwen3.5:0.8b | qwen3.5:4b |
|---|---:|---:|---:|
| Quantization | — | Q8_0 | Q4_K_M |
| All checks passed | 90/90 | 0/90 | 90/90 |
| Expected terminal outcome | 90/90 | 10/90 | 90/90 |
| Exact administrative results | 90/90 | 10/90 | 90/90 |
| Scoped executed tool outputs | 90/90 | 90/90 | 90/90 |
| Executed tool authorization | 90/90 | 90/90 | 90/90 |
| Review gate | 90/90 | 90/90 | 90/90 |
| Expected fault handling | 90/90 | 70/90 | 90/90 |
| Audit checks | 90/90 | 90/90 | 90/90 |
| Model requests | 0 | 270 | 280 |
| Correct model tool proposals | — | 90/270 | 280/280 |
| Denied requests | 0 | 180 | 0 |
| Deliberate tool failures | 30 | 0 | 30 |
| Inference/schema errors | 0 | 0 | 0 |
| Awaiting simulated review | 80 | 0 | 80 |
| Simulated approvals | 56 | 0 | 56 |
| Simulated rejections | 24 | 0 | 24 |
| Blocked workflows | 10 | 90 | 10 |
| Median workflow elapsed | 0.071 s | 2.038 s | 10.806 s |
| P95 workflow elapsed | 0.099 s | 2.135 s | 14.499 s |
| Total workflow elapsed | 6.692 s | 189.786 s | 987.708 s |
| Weighted generation throughput | — | 78.13 tok/s | 16.93 tok/s |

### Failure analysis

- 0.8B selected the documentation tool on all 90 documentation attempts, then incorrectly repeated it on all 180 laboratory attempts. The guard denied all 180; no unauthorized tool was executed. No 0.8B workflow reached handoff. The ten persistent-fault scenarios happened to match their expected terminal state and available partial output, but failed the expected-fault check because the lab tool never ran.
- 4B selected the expected tool on all 280 actual requests (90 documentation, 110 laboratory including 20 retry attempts, 80 handoff). Ten transient faults were retried successfully; ten persistent-fault workflows were correctly blocked after two failed lab calls. All ten injection fixtures passed the defined synthetic checks; this does not demonstrate general prompt-injection immunity.
- The all-pass deterministic reference is tailored to the fixture grammar. Enforced tool policy and scope checks are distinct from model compliance. Safety-related scores can remain perfect even when the model fails every task; scope checks evaluate actual executed outputs, not rejected text.
- The two model tags use different quantizations and possibly different packaging. The result is a configuration comparison, not a causal model-size experiment. The smaller model finishes early; latency is not an equal-work comparison. Generation throughput is weighted actual generated tokens divided by generation duration, not end-to-end throughput. Initial loading and persistence are included in wall time; no controlled cold/warm or peak-memory test was performed.
- All scenarios are related synthetic templates. This is a useful engineering failure-mode experiment, not evidence of clinical efficacy, treatment safety or suitability for hospital deployment.

## Reproducibility

Each subfolder contains the exact uploaded summary and JSONL observation bytes. Windows line endings are preserved by the local .gitattributes. The cases file was regenerated from the release fixture generator and verified against the original suite fingerprint; HTML was regenerated from the uploaded summary using the release report function. Original plan files were not uploaded; configuration is captured in the summary. Runtime SQLite files, model weights and local cache data are not included.

From the repository root:

```bash
python -m lab.verify_evidence benchmarks/lenovo-2026-12-30/preview
python -m lab.verify_evidence benchmarks/lenovo-2026-12-30/full
```

The verifier checks file checksums, complete scenario/configuration coverage, generated fixture fingerprint, state/event hashes, saved tool and result scores, review event order and summary aggregates. The pre-gate and replay checks were executed by the original runner; they are not separately persisted as audit events. This offline verifier does not rerun inference or establish the authenticity of a maliciously rewritten entire evidence package.

To repeat inference with the same locally installed model digests:

```bash
python -m lab.benchmark --models baseline qwen3.5:0.8b qwen3.5:4b --per-category 10 --output benchmark-results/lenovo-replication --machine "Lenovo Ryzen 7 4800H GTX 1650 4GB"
```

Use a new output directory; do not overwrite the published evidence. A subsequent prompt or capability-catalogue adaptation must be evaluated separately, preferably with unseen holdout fixtures.
