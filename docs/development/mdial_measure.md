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

## New externally pinned studies

Use the v2 intake when each attempt has an original receipt. The phase
analyzer above remains the arithmetic implementation. Keep pilot and
confirmatory assignments, assignment access, solutions and answers separate.

```sh
python scripts/myravant_study.py --template pilot --output "$LAB/eight.json"
python scripts/myravant_study.py --template confirmatory --output "$LAB/forty.json"
```

The templates are empty slots. A is the baseline and B is the candidate.
The pilot covers discovery, resumption, test writing, integration, debugging,
persistence, ambiguity and original design. The confirmatory counts are 4
discovery, 6 implementation, 6 integration, 4 generation, 4 testing,
4 diagnosis, 4 persistence, 3 authority, 3 public and 2 architecture.
Preserve slot order and cache treatments. Seal the matching, sampling,
stopping and exclusion policy before showing any assignment. Use unique
difficulty-matched clusters and prospectively reviewed criteria. Record study
exposure, including work used for development. Do not seed confirmatory work
with already solved cases. Independently assess the alternating order for
carryover and confounding before making a causal claim.

Use external, regular files named by the lowercase SHA-256 of their exact
bytes in a single object directory. Keep independently retained digests of
the completed plan and the later ledger. The two files are different roots.
Never include private receipts, identity records or solutions in Git.

1. In the plan, model and policy reference objects. Each case includes source,
   assignment and criteria object IDs, a cluster and difficulty. Use one
   model configuration and criteria per pair. Specify a direct work unit or
   null, plus separate estimate and subscription units when measured. Freeze
   positive [numerator, denominator] fractions for implementation and
   maintenance in each arm. Zero *observed cost* requires evidence.
2. The ledger has protocol (the frozen plan digest), exposure, costs and runs.
   Exposure references the custodian record of prior case IDs and clusters.
   Costs map each arm and cost class to an original receipt for work and
   seconds **outside** measured windows. Include human time, retries,
   rejected work and maintenance inside a window only once.
3. Supply a run object ID per slot and arm in the assigned order. Pin each
   result, independent disposition and list of chronological event IDs.
   Use contiguous whole-second clocks per arm starting at zero, excluding
   the opposite arm. Preserve actual non-overlapping started_at timestamps.
   Model waits explicitly. Non-wait attempts count from one and carry a
   unique receipt, original bytes, outcome, phase, unit and meter. Provide
   a distinct verifiable usage extract for each metered event. Reusing
   another event's usage record with a different ID is invalid. A missing
   measurement stays null. A wait cannot carry direct work. Only the final
   successful work can support acceptance.
4. See tests/test_mdial_study.py for an executable **synthetic** encoding
   example. Never include those records in the study. Record local seconds,
   context bytes, human seconds, estimated work and subscription units
   separately. Include negative quality observations and withdrawn results.

```sh
python scripts/myravant_study.py --plan "$PLAN" --plan-sha256 "$PLAN_PIN" --ledger "$LEDGER" --ledger-sha256 "$LEDGER_PIN" --objects "$OBJECTS" --output "$LAB/result.json"
python scripts/myravant_study.py --plan "$PLAN" --plan-sha256 "$PLAN_PIN" --ledger "$LEDGER" --ledger-sha256 "$LEDGER_PIN" --objects "$OBJECTS" --verify "$LAB/result.json"
```

The second call reconstructs both arm totals and the complete output. Missing
direct work suppresses the workload comparison. Missing elapsed charges
suppress net throughput. Use gross and net rates per accepted unit only for
the same nonempty accepted set with passing quality. The threshold screen
reports 3×, 4× and 5× independently. The 75% workload screen uses net direct
work. Missing bounds are unverified. No screen is a certificate. Check
off-ledger omissions, allocation, source equivalence, independent acceptance,
sampling and meter authenticity separately.

### Preserve distinct historical observations

The earlier direct 21.015 s and MDIAL 26.840 s execution added 27.72%.
Keep this separate from the 90.86% context-byte reduction, 54.4% repeated
symbol lookup improvement, 34.8% import discovery improvement, approximately
9.1% warm compilation improvement and the reported 8.214 s to 0.414 s
incremental index query. These are different measurements. A new six-check
trial must identify the commands, case identities, process count, cache
state, preparation costs, restart granularity and retained artifacts. Report
test-only timings separately from reusable evidence and never convert local
time into model usage, account savings or accepted production throughput.
