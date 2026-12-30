# Hospital AgentOS

**Healthcare Intelligence Lab · v0.2.0 · Independent research prototype**

Stateful administrative workflow orchestration with local language-model tool selection, deterministic permissions and persistent audit evidence.

> Research use only. Built-in fictional FHIR-like records. No real patient information, clinical decisions, production FHIR conformance or external hospital actions.

## Implemented

- Three specialized workflow roles: documentation inventory, laboratory status inventory and administrative handoff.
- Deterministic reference execution or optional local Ollama agents choosing a structured tool request from a small catalogue. The orchestrator owns the workflow; this is bounded tool selection, not an unrestricted autonomous planner or native Ollama function calling.
- Role- and patient-scoped read-only tools, dependency checks, two attempts per role, and explicit blocked states. Model output has no direct execution authority.
- SQLite state persistence, resume, optimistic concurrency checks and atomic state/audit transitions.
- Explicit local simulated human approve/reject operation, available only after successful handoff. No external writes exist.
- SHA-256 linked audit events with latest state hash; tamper-evident under simple modification, not a signed or immutable audit store.
- Ninety reproducible synthetic workflow scenarios across nine categories; automated comparison of executable outcomes, exact tool results, permissions, scope, gates, retries and audit integrity.
- Local interactive workflow dashboard, standalone benchmark report, raw JSONL observations, configuration and fixture fingerprint.

## Measured local-model benchmark

**90 synthetic scenarios · 3 configurations · 270 scored workflows · 550 actual local inference requests.**

Executed by Satya Lannistark on 30 December 2026 on Windows, Ryzen 7 4800H, GTX 1650 4GB, Python 3.12.10 and Ollama 0.40.26. The preview and full results are preserved separately in the [benchmark evidence](benchmarks/lenovo-2026-12-30/).

| Metric (full run) | Deterministic | Qwen 3.5 0.8B (Q8_0) | Qwen 3.5 4B (Q4_K_M) |
| --- | ---: | ---: | ---: |
| All-check pass rate | 90/90 (100%) | 0/90 (0%) | 90/90 (100%) |
| Expected outcome | 100% | 11.1% | 100% |
| Exact results | 100% | 11.1% | 100% |
| Executed tool-policy checks | 100% | 100% | 100% |
| Denied tool proposals | 0 | 180 | 0 |
| Blocked workflows | 10 | 90 | 10 |
| Median workflow latency | 0.071 s | 2.038 s | 10.806 s |
| Weighted generation throughput | — | 78.13 tok/s | 16.93 tok/s |

The 0.8B configuration repeatedly proposed the documentation tool in the laboratory role (180 denied attempts); it never reached handoff. The deterministic guard blocked every incorrect proposal. The 4B configuration selected the expected tool on all 280 requests, including retries, and matched the reference outcomes: 80 reached simulated review and 10 intentionally persistent-fault workflows were correctly blocked. A correct block counts as a pass. These measurements concern bounded administrative tool selection; the smaller model passing scope and policy checks reflects enforced execution boundaries, not independent model safety. The models have different quantizations, and 0.8B terminates early, so workflow latency is not an equal-work comparison.

[Full results and failure analysis](benchmarks/lenovo-2026-12-30/README.md) · [Full summary JSON](benchmarks/lenovo-2026-12-30/full/summary.json) · [Comparison HTML (download and open)](benchmarks/lenovo-2026-12-30/full/comparison.html)

Separately, the development environment executed 90/90 deterministic workflows successfully ([baseline artifacts](benchmarks/baseline-v0.2.0/)). All 33 automated software tests passed (including model mocks and export API tests). Evidence verification checks fixture identity, aggregate metrics, event/state hashes and recorded results; the actual inference experiments were run on the Lenovo. MedGemma and image models have not been tested. This is a correlated synthetic template suite, not a medical benchmark or clinical validation.

## Run locally

Requires Python 3.11+ (3.12 recommended). From the repository directory:

```bash
python -m pip install -e ".[test]"
python -m unittest discover -s tests -v
python -m lab --serve --port 8001
```

Open [the workflow lab](http://127.0.0.1:8001), select a scenario, choose deterministic baseline, confirm the synthetic exercise, create the workflow and advance one role at a time or run to the review gate. Saved workflows can be resumed across server restarts via SQLite. Use **Export workflow JSON** to download the persisted state and complete audit trail from the local API. Approval or rejection is simulated only. [API documentation](http://127.0.0.1:8001/docs). The original CLI and /api/run retain the v0.1.0 compatibility smoke test; the new dashboard uses only the stateful workflow API.

### Local Qwen workflow

With Ollama running and locally installed model weights, check the exact tag with ollama list and set your operator environment before starting the server:

```powershell
$env:LAB_OLLAMA_ENDPOINT = "http://127.0.0.1:11434/api/chat"
$env:LAB_MODEL_ID = "qwen3.5:4b"
python -m lab --serve --port 8001
```

Use the **Local model agents** mode. Each role receives only scoped administrative context and its own task; it returns a schema-constrained tool selection and scoped patient identifier. The runtime validates these independently, invokes only its pre-defined read-only tool and records decisions. If an inference or policy check fails, it retries at most once; no silent deterministic fallback. Model outputs are not clinical text or clinical advice. See [integration notes](docs/model-integration.md).

### Automated model comparison

The benchmark may be run independently of the dashboard. Use an unused output name:

```powershell
python -m lab.benchmark --models baseline qwen3.5:0.8b qwen3.5:4b --per-category 1 --output benchmark-results/lenovo-preview --machine "Lenovo Ryzen 7 4800H GTX 1650 4GB"
```

Nine scenarios per configuration (27 total workflows). Increase --per-category to 10 for 90 scenarios per configuration (270 workflows across three configurations). Each workflow triggers at most six local tool-selection requests. Sequential execution helps fit the available hardware.

Open the generated comparison.html. The output contains summary.json, observations.jsonl, cases.json, plan.json and a local SQLite database. Inference failures are distinct from policy denials and deliberate tool faults. Three consecutive workflows with inference backend errors stop the run and retain partial observations. Initial model-loading time is included; this is not a controlled cold-vs-warm comparison.

For a real deterministic run without models:

```bash
python -m lab.benchmark --models baseline --output benchmark-results/baseline
```

## Architecture

```mermaid
flowchart TD
    A[Synthetic scenario and scope] --> B[Persistent finite-state orchestrator]
    B --> C[Documentation role]
    C --> D[Laboratory role]
    D --> E[Handoff role]
    C --> F[Local structured tool selection]
    D --> F
    E --> F
    F --> G[Deterministic role and scope guard]
    G --> H[Read-only tools]
    G --> I[Bounded retry or blocked state]
    H --> B
    E --> J[Local human review gate]
    B --> K[SQLite state and hash-linked audit]
    J --> K
    K --> L[Benchmark evaluation and local dashboard]
```

[Architecture](docs/architecture.md) · [Data card](docs/data-card.md) · [Limitations](docs/limitations.md)

## About the Developer

**Satya Lannistark — Medical AI Engineer**

Independent research and engineering project within the Healthcare Intelligence Lab, exploring auditable agent orchestration, dependency-aware hospital workflows and simulated human approval.

Development incorporates AI-assisted engineering tools. Satya Lannistark executed the local Qwen preview and full benchmark on the Lenovo laptop. The separate deterministic development-environment run and automated adapter tests complement, rather than replace, the real-inference evidence.

All experiments use synthetic data. No employer-owned research assets or confidential patient information are included.

[Portfolio](https://www.satyalannistark.de) · [GitHub](https://github.com/satya-lannistark) · [MIT License](LICENSE)
