# Paired evaluation on a frozen protocol

Use this development-only analyzer on externally collected observations. It never grants acceptance or dispatches work. The earlier eight-pair subprocess experiment lacks production acceptance and direct usage records. Do not import it as a production sample.

Before opening assignments, independently freeze the protocol bytes, sampling design, meter, matching rules, time boundaries, quality criteria, amortization and source. Keep the SHA-256 outside the working data. Use an external directory for evidence.

```sh
python scripts/myravant_measure.py "$LAB/plan.json" "$LAB/observations.json" --plan-sha256 "$PIN" --output "$LAB/result.json"
```

The plan object contains cases, phase, sampling, work_unit and amortized_overhead. The latter maps A and B to total allocated installation and maintenance work in the same direct unit across the entire arm. Use null for unknown costs. Work units are measured_model_tokens, model_execution_seconds or null. Do not infer units from packet bytes or operating system clocks. Record account quota, purchases, human time, compute and external costs separately.

Each case carries id, source, criteria, cache, difficulty, cluster and category. The observations array repeats those fields once per arm per case. Add arm (A baseline or B candidate), accepted and quality booleans, review and evidence references, unit, window (start and end seconds on a common arm clock), active (array of intervals within that window), and attempts. Each attempt contains direct_work and its meter reference. Use null for an unknown amount. Include failed work, reviews and retries. Tests contain synthetic input examples only.

Gross and net workload divide all recorded work by accepted outputs. Net includes allocated overhead. Throughput divides accepted outputs by elapsed hours including gaps. The active rate uses the union of active intervals. Idle and external waits need separate attribution. Include all work from start to final disposition in arm windows. Shared time across concurrent tasks counts once. Missing usage propagates to unknown reductions.

Only confirmatory phase with sampling set to independent-serial-pairs, the original queue MIX, unique clusters, contiguous serial clocks and all quality and acceptance results passing can produce experimental bounds. 10,000 paired draws within categories use seed 627 and the 250th ordered value for each one-sided lower bound. This conservatively splits 5% between two metric families. Throughput thresholds are nested. Small strata and dependence can invalidate coverage. The screen cannot authenticate references, randomization, blinding, workload completeness or independent review. Submit those and the sampling assumptions to an independent reviewer. No approval or certification follows from the output.

For repeated direct symbol resolution use the existing optional external cache directory. Results are disposable local hints. Omit caching for a fresh parse or after suspected tampering. The digest catches corruption but a writer controlling the cache can replace it. Keep trusted caches private. Revert this draft or omit the analyzer and cache to return to the parent workflow. No runtime migration is needed.

Compare workload reductions only when both arms meet quality requirements and
accept the same nonempty set of case IDs. Otherwise inspect arm costs and rates
separately. Partial matches cannot qualify the confirmatory bounds.

## Checking phase records before aggregation

For new phase measurements, retain the observation's events and protocol_digest
with the derived row. Use unique receipt identifiers across cases and arms,
including waits. The analyzer rebuilds times and workload from the events and
checks the parsed plan's canonical digest. Keep the separate external raw plan
pin for the CLI. Use an isolated directory and supply only approved measurement
fields, as the output of observation now retains the supplied event records.

Do not mix phase rows with legacy direct observations. Use the original tooling
for earlier phase summaries without events. Never reconstruct missing events
from totals. Pure direct observations remain supported. This consistency check
cannot authenticate raw events, detect removal of every phase marker, validate
external exposure records or grant production acceptance. Independent review
and externally retained source evidence remain necessary.
