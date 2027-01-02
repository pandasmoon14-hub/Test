# DEC599 visual method commitment v1

This successor to #600 implements the bounded acquired-method writer admitted
by DEC638. It is a development candidate and is not yet connected to WORLD-1
checkpoint composition or a production provider. It does not make a native
actor capable of training, finding a source or using Shared Sense.

## Owner and contract

`persistent_world_native_competency.py` owns a single DEC599 visual method
grant for one campaign and actor. It adds no general XP, attribute, competency
rating, RNG or other method. `CompetencyRequest` names a command, actor,
campaign, common-prior world digest, two or more session identities and trial
identities. `CompetencyAuthority.resolve` must authenticate that exact actual
world root, current actor and historical producer versions, and return an
owner reader plus a unique authority receipt. The reader must validate actual
committed payment, work, feedback, trials, performance and assessments,
including causal ordering and qualification. Caller assertions, fixture data
and this repository's isolated test reader do not satisfy that requirement.

The writer uses Lane 03's `acquisition_evidence` join. Exactly one grant is
committed only when at least two distinct qualified four-hour sessions and all
three distinct demonstrated trial criteria are proven. The receipt binds the
request, evidence, authority receipt and prior/new digest. Retry of the same
command and request returns the prior result. A different request after a grant,
stale state, missing evidence, foreign actor or invalid authority fails before
returning a new state. The immutable result must be installed atomically by the
existing WORLD-1 owner. The writer itself performs no I/O or world write.

`serialize_native_competency` and `restore_native_competency` replay the grant
against the historical authority and compare the full serialized receipt. They
are standalone component functions, not a new campaign checkpoint format.
Integration must bind the grant to the actual WORLD-1 group and retained
historical owner roots before reporting persistent campaign execution. Source
recovery, formation, RNG, fitting, observations and actual trial records remain
with their respective owners.

## Source and remaining dependency

DEC638 requires the exact source constitution and actual actor-specific source
and body evidence. DEC593 selected the initial B0 formation reference, starting
empty after 48 qualified hours and 12 g of actual compatible material. The
selected source text requires a viable formative response, connected path,
actual bodily support and a controlled production/output test. Ilen and Senn's
original #595 allocations provide no such extraordinary source. No initial
stock is created here. The previously identified DEC593 access discrepancy
still requires source reconciliation. Do not implement production admission by
assuming the example rate or assigning the reference to an unrelated body.

The next integration requires executable AFQR16 source and body histories,
AFQR04 qualified common-prior spans, AFQR19/20/10 trial and feedback producers,
and grouped source settlement. Restore must obtain those exact historical roots
from durable owner history, rather than depend on a temporary test dictionary.
Lane 03 owns the Shared Sense domain qualification and trial semantics. Lane 01
owns this writer and shared WORLD-1 composition and checkpoint wiring.
