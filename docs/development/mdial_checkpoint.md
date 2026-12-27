# Rechecking local task evidence

Run `python -m pytest -q tests/test_mdial_checkpoint.py tests/test_mdial_queue.py` to exercise the two-step fixture and stale-evidence paths. The test uses a fixed local target in a disposable Git checkout.

Use the [queue v2 execution binding](mdial_queue.md) and original specification. Standalone CLI checks and old unbound reports remain historical feedback only. Execute again under the approved binding before proposing a result. A replacement parent fingerprint or scope requires a new downstream execution. Preserve the JSON, logs and pytest XML together. Pass checkpoint the task, spec, acceptance.json path, a new proposal.json beside it, and current coordinator facts. The resulting fingerprint is a proposal. Obtain independent validation of source, authority, results and evidence provenance before entering the fingerprint in the coordinator's trusted review set. Never read that set from the worker directory.

On restart, recover takes current definitions, current authorized scope digests, independently retained reviewed fingerprints and a sequence of (key, spec, proposal path) entries. Use a clean checkout, preserve original paths and logs, and pass current resource availability. It revalidates each proposal in prerequisite order. Inspect the rejection map before using returned facts. An expired approval, changed dependency or altered log requires re-verification. Refresh again immediately before lease claims and returns. This cannot detect a dishonest coordinator or replace human acceptance.

Rollback by omitting recovery and rebuilding the trusted evidence snapshot manually. Keep old reports intact. No service is started.
