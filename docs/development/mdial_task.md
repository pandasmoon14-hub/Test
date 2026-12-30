# Compile context from an acceptance run

Use a clean checkout, a tracked acceptance specification and one top-level Python
definition. The optional evidence argument consumes the original local acceptance
directory with its logs. Without evidence, the first criterion stays open.

```sh
python scripts/myravant_task.py docs/development/feedback_acceptance.json src/astra_runtime/myravant_water_application.py WaterApplication --base origin/main --cache-dir ../cache --evidence ../check/acceptance.json --output ../water-context
```

Start with task.json. It identifies the first open criterion, definition, selected
references and candidate tests. Compare required_test from the open criterion
with tests derived from direct references. Check unresolved for gaps in the
route, sources and relationship between the test and subject. The selected symbol is supplied by the caller. The
tool does not establish that this symbol implements the open criterion. An open
manual check stays manual. Expand the definition, complete reference list, packet
and navigation view from the same directory before changes. Verify the recorded
file hashes, live base, current permissions and later decisions independently.

The resolver parses tracked modules and direct importers. It follows explicit
aliases, relative imports and module-qualified calls. A member call identifies
the receiver spelling, not the method implementation or the runtime object.
Parameter shadowing, rebinding and implicit scopes can remove matches. Check the
gap list. Receiver writes are explicit stores or deletions on self in ordinary
methods. Mutating calls, descriptors, inherited operations, dynamic routes,
conditional imports and re-exports require further inspection. Test names are
suggestions and must not narrow certification. The existing import cache is optional.

The command writes a new directory outside the checkout. Discard incomplete
directories and regenerate after a change. The original packet, impact, check
and resume commands remain usable independently. No runtime or workflow changes.

## Prepare several related previews

Compile multiple subjects of the same tracked specification on a stationary
checkout. Keep the request list, cache and output outside the checkout.

```json
[
  {"criterion":"tooling","path":"scripts/myravant_assist.py","symbol":"acceptance"},
  {"criterion":"existing-portability","path":"scripts/myravant_dev.py","symbol":"verify"}
]
```

```sh
python scripts/myravant_task.py docs/development/feedback_acceptance.json --base "$BASE" --requests "$LAB/requests.json" --cache-dir "$LAB/facts" --output "$LAB/views"
```

Inspect index.json and the numbered expansions. Each view has its own source
and criteria fingerprints. The group reuses a single import graph and parsed
trees for up to 32 requests and rechecks the inputs before returning. End
the session before edits. Use the individual evidence path to resume after
a failed check. No preview authorizes automated execution.
