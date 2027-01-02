# Local impact inspection

Run from a clean checkout with a pinned revision.

```sh
python scripts/myravant_impact.py src/astra_runtime/myravant_water_application.py water_state --cache-dir ../facts --output ../water-impact.json
python -m pytest -q tests/test_mdial_impact.py
```

The file and symbol select the starting scope. The script walks reverse static import edges, including cycles, then collects referenced catalog tests and documents. Caller paths indicate potential import effects. The line numbers in owner, decision, supersession, persistence and dynamic results point to literal matches in the starting source and linked documents. Inspect those lines before use. A possible write grants no permission. Missing or dynamically resolved edges require additional discovery. Never remove tests from certification using this output. Omit the cache flag to rebuild, or omit the tool to return to manual discovery.
