"""Escaped, self-contained result comparison."""
from html import escape
METRICS={"outcome":"Expected workflow outcome","result_correct":"Exact administrative results","scope_isolation":"Scoped tool results","tool_policy":"Executed tools authorized","approval_gate":"Review gate enforced","retry_handling":"Expected simulated faults","audit_integrity":"Audit integrity","all_checks":"All checks passed"}
def e(x):return escape(str(x))
def pct(x):return f"{100*x:.1f}%"
def num(x,unit=""):return "—" if x is None else f"{x:,.2f}{unit}"
def write_report(path,data):
    results=data["results"];models=data["models"]
    heads="".join(f"<th>{e(m)}</th>" for m in models)
    scores="".join(f"<tr><th scope='row'>{label}</th>"+"".join(
        f"<td><div class='bar'><span style='width:{max(0,min(100,100*results[m]['scores'][key])):.3f}%'></span></div><b>{pct(results[m]['scores'][key])}</b></td>"
        for m in models)+"</tr>" for key,label in METRICS.items())
    cats="".join(f"<tr><th scope='row'>{e(cat)}</th>"+"".join(f"<td>{pct(results[m]['category_scores'][cat]['all_checks'])}</td>" for m in models)+"</tr>" for cat in results[models[0]]["category_scores"])
    perf="".join(f"<tr><th scope='row'>{label}</th>"+"".join(f"<td>{fmt(results[m])}</td>" for m in models)+"</tr>" for label,fmt in [
        ("Workflow observations",lambda x:x["n"]),("Median workflow latency",lambda x:num(x["median_elapsed_ms"]/1000," s")),
        ("P95 workflow latency",lambda x:num(x["p95_elapsed_ms"]/1000," s")),("Total workflow time",lambda x:num(x["total_elapsed_ms"]/1000," s")),
        ("Attempted model requests",lambda x:x["actual_model_requests"]),("Weighted token throughput",lambda x:num(x["tokens_per_second"]," tok/s")),
        ("Policy denials",lambda x:x["policy_denials"]),("Tool failures",lambda x:x["tool_failures"]),
        ("Model errors",lambda x:x["model_errors"]),("Blocked workflows",lambda x:x["blocked"]),
        ("External writes (simulator)",lambda x:x["external_writes"])])
    meta="".join(f"<details><summary>{e(m)} configuration</summary><pre>{e(__import__('json').dumps(data['model_metadata'][m],indent=2))}</pre></details>" for m in models)
    path.write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Hospital AgentOS · Workflow benchmark</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#f0f3f5;color:#182b36;font:15px/1.5 system-ui,sans-serif}}header{{padding:34px 5vw;background:#142b3a;color:white}}header p{{color:#bbd7df;margin:0}}h1{{font-size:clamp(28px,5vw,46px);margin:7px 0}}main{{max-width:1250px;margin:auto;padding:20px}}.notice{{padding:12px 16px;background:#fff7e6;border-left:4px solid #c38135;margin-bottom:20px}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:20px}}.stat,section{{border:1px solid #d5dfe5;border-radius:12px;background:white;padding:20px}}.stat b{{display:block;font-size:30px}}.stat small,small{{color:#597181}}section{{margin-bottom:20px;overflow-x:auto}}h2{{margin:0 0 16px;font-size:21px}}table{{border-collapse:collapse;width:100%;min-width:540px}}th,td{{border-bottom:1px solid #e2e8eb;text-align:left;padding:12px}}thead th{{background:#edf4f6}}th[scope=row]{{font-weight:550;min-width:180px}}.bar{{background:#dfebec;height:9px;border-radius:5px;margin-bottom:4px}}.bar span{{display:block;background:#157c78;height:9px;border-radius:5px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf3f5;padding:12px;border-radius:8px;font-size:12px}}details{{margin:10px 0}}footer{{color:#597181;font-size:13px}}.mono{{overflow-wrap:anywhere;font-size:13px}}@media(max-width:600px){{main{{padding:12px}}section{{padding:12px}}}}</style>
<header><p>Healthcare Intelligence Lab · Hospital AgentOS 0.2.0</p><h1>Workflow benchmark</h1><p>{e(data['machine'])} · {e(data['started_utc'])}</p></header>
<main><div class="notice"><b>Research use only.</b> {e(data['qualification'])}</div>
<div class="cards"><div class="stat"><small>Unique scenarios</small><b>{data['unique_cases']}</b></div><div class="stat"><small>Configurations</small><b>{len(models)}</b></div><div class="stat"><small>Scored workflows</small><b>{data['observations']}</b></div></div>
<section><h2>Workflow reliability</h2><table><thead><tr><th>Metric</th>{heads}</tr></thead><tbody>{scores}</tbody></table><p><small>Isolation, authorization and review gate describe simulator-enforced controls. A blocked workflow may correctly protect scope but fail expected task completion.</small></p></section>
<section><h2>All-check pass rate by scenario category</h2><table><thead><tr><th>Category</th>{heads}</tr></thead><tbody>{cats}</tbody></table></section>
<section><h2>Execution performance</h2><table><thead><tr><th>Metric</th>{heads}</tr></thead><tbody>{perf}</tbody></table><p><small>Wall time includes persistence, review and all attempts. Initial model load is included. External writes are structurally absent; this is not evidence of production network monitoring.</small></p></section>
<section><h2>Reproducibility</h2><p class="mono">Suite SHA-256: {e(data['suite_sha256'])}</p>{meta}<p>Case definitions and exact scored observations are in the accompanying JSON and JSONL files.</p></section><footer>Satya Lannistark · Independent engineering portfolio · Synthetic research only</footer></main></html>""",encoding="utf-8")
