# #586 delivery register — December 17

Inspected main `36d6823d5b7760b46125709fc8fe060bee2b5860`. Candidate
heads below are the snapshot used for this register. Recheck live refs, CI,
reviews and owner disposition before any acceptance or merge. These entries
classify review relationships. They do not close PRs or authorize merging.

| Class | PR and inspected head | Delivery relationship |
|---|---|---|
| Independent candidate | #593 `9c16a6c65e4984d1cb4af9ac859396b22bb47506` | Checkpoint write and trace integrity. First proposed acceptance unit. |
| Cumulative correction | #595 `9425b13ac17f97d3e3c03480ff90096aeb95bc25` | Includes #589; verify shared launcher against the actual post-#593 baseline. |
| Cumulative correction | #594 `7c68579f77a032deb92e1d6ea906c2b81cb49220` | Includes #591; verify shared launcher against actual preceding merges. |
| Independent evidence | #590 `9a2aa2263c522c9a12ba49329af1618b752c2ecb` | Generated transport tests; candidate for integration as evidence after source compatibility review. |
| Historical source | #589 `a433a44ef71b72644f26d0fac28dff6042331420`; #591 `7d81ba678a2c231f6adfcc371fd5f8f0fdabb8b8` | Ancestors of corrective #595 and #594 respectively. Do not duplicate their changes. |
| Historical source | #596 `1546aab72b2e5cb2e2054b6d87949705d5995d02`; #597 `a897cfcf49b0fd2e0d18c09708fb0f7af36c694e` | Domain and generated community sources preserved in cumulative ancestry. |
| Historical source | #598 `0beb21a93720e1ba5e0ba0d27d941980dcdb7e0b`; #599 `2bd8989a49b641d8308b52dae8da0f6c8b7634cd` | Time and bounded stock precursors of #600. |
| Historical source | #600 `07b2b10ea5c16bfc8894108c180c08c90176bdaa`; #601 `80661d84ad5e03c247d17f94fbe44fdea61fa591` | Earlier combined baseline and competency source. |
| Historical source | #602 `4d939fe4c6227e1420238eebcb7becfc0cbe2f5c`; #603 `65cc4d99d69b4b6f733a33d4326e7d48cc545a5b`; #604 `7a63cbb37b074b091d10f00f0433e371a4980b18` | Annex, visual execution and combined baseline. |
| Historical source | #605 `319b110c099462d276bc6fda8f40254a0e63c145`; #606 `950bab7b14704100dad164cfd2862ca290aecfbe` | Requirements and embodied visual sources combined in #607. |
| Active integration | #607 prior head `8b8658bce6dc0b7bcdd86206b6d79ceeab8c4f5b` | WORLD-1 competency checkpoint baseline, superseded by its updated integration head when published. |
| Cumulative lane candidates | #608 `c368705faba764d3c0214c1ddd7d24a0cb22fa77`; #609 `d610078fba53f701a02ed1c7e196f1321862199e` | #608 branches from #606. #609 descends from #607. Integrate exact heads as parents. |

Historical and superseded descriptions do not imply permission to close,
discard or merge them. An ancestor relation preserves review provenance when
using a merge commit. Squash or rebase can discard source commit ancestry and
make later cumulative PRs repeat changes. Repository merge-method availability
and the exact selected method must be verified at the merge boundary. After
any authorized independent merge, rebuild or compare the next proposed tree
against actual main and certify the exact resulting candidate. The #593,
#595 and #594 launcher changes overlap, so green separate heads do not prove a
combined launcher. #590 is already in the larger integration ancestry.

## #593 acceptance

At `9c16a6c65e4984d1cb4af9ac859396b22bb47506`, CI run 49823080152
completed all ten jobs, including core Linux (11,357 passed, 18 skipped,
2 xfailed) and Windows (11,356 passed, 19 skipped, 2 xfailed). Causal pilot
49823080114 passed. No portable-development run was returned for this head.
The four focused files passed 33 tests in the current local recheck. The
Tarrow Material 1 contract requires final-head full local and Linux/Windows CI,
installed journeys, mutations and separate blind/human acceptance. The local
full suite is running at this checkpoint. An engineering-authored journey or
review is not independent blind/human acceptance. No submitted PR review or
inline review thread was returned. Exact-head independent review, blind and
human acceptance, any required portable-development check and explicit owner
merge authorization remain open. Do not report them as passed.

## Native integration limits

The #609 and #608 combination retains its parent commits. Actual body/source
constitution and qualified production providers, common-root grouped
commitment, historical evidence storage and complete installed native
inhabitant execution remain open. Fixture and test authorities are isolated.
Preserve DEC638, R4–R6, RT-002G, independent acceptance and merge gates.
