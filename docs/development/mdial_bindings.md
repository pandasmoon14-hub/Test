# Disposable fixture adapters

Run from a verified checkout with its package installed. Select water, material or time. The output directory must be new and outside the checkout.

```sh
python scripts/myravant_bindings.py water ../review-water
python -m pytest -q tests/test_mdial_bindings.py
```

The generator uses the existing test plan and three reviewed owner calls. It emits a Python adapter with apply and reload functions. The timed adapter returns an iterator, so the caller observes each acknowledged step. Handwritten tests provide independent expectations within this engineering exercise. No independent reviewer or blind player is implied.

The specification is a closed selection. Changes to inputs require explicit review of the binding, owner method and target. The generator cannot register runtime behavior. Use restore_missing only with a trusted disposable directory and an independently retained SHA-256 of the adapter. It creates the missing file exclusively and refuses drift or hand edits. To roll back, discard the disposable output and use existing manual fixtures.
