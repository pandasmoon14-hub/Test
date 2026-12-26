# Disposable fixture adapters

Run from a verified checkout with its package installed. Select water, material or time. The output directory must be new and outside the checkout.

```sh
python scripts/myravant_bindings.py water ../review-water
python -m pytest -q tests/test_mdial_bindings.py
```

The generator uses the existing test plan and three reviewed owner calls. It emits a Python adapter with apply and reload functions. The timed adapter returns an iterator, so the caller observes each acknowledged step. Handwritten tests provide independent expectations within this engineering exercise. No independent reviewer or blind player is implied.

The specification is a closed selection. Changes to inputs require explicit review of the binding, owner method and target. The generator cannot register runtime behavior. Use restore_missing only with a trusted disposable directory and an independently retained SHA-256 of the adapter. It creates the missing file exclusively and refuses drift or hand edits. To roll back, discard the disposable output and use existing manual fixtures.

## Differential route checks

Run `python -m pytest -q tests/test_mdial_routes.py tests/test_mdial_water.py`.
Two separately prepared worlds compare the parsed locality request with the
generated adapter. The tests count owner executions on successful requests,
match the journal receipt, compare messages, restore a separate object, and
retry the now-unavailable action. A second attempt here is a new refusal.
The installed terminal and receipt-key retry require separate checks.

The offline reducer in scripts/myravant_reduce.py accepts only a trusted local
classifier. Use a fresh fixture per evaluation and return a nonempty stable
failure signature, or None for an invalid or successful history. The budget
counts every evaluation, including initial and final checks. A timeout yields
no completed result. Water and material mutations are test-only. A result is
minimal under single-step deletion, with no claim of global shortest length.
