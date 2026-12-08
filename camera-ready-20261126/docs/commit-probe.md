# Atomic commit and revocation: zero-model mechanism probe

Recorded at 2026-11-26 06:55 UTC (2026-11-25 local project session).
Baseline source commit: `5ea0103073f1ff005eaa204e0ace8ef589705670`.

## Purpose and scope

This new, additive probe addresses R2-Q4: evidence can be eligible when retrieved
but revoked before a generated memory is committed. It also checks a bounded
part of R1's dependency question: multiple recorded inputs, a derived-memory
input, a two-level cascade, and a diamond dependency graph. Fixed synthetic
payloads stand in for completed generation. No generator, judge, embedding
service, external API, or paid computation is invoked.

The probe imports the historical `ProvenanceGraph`, `SemanticCache`, and
`CacheEntry` from `scripts/state.py` without editing them. A new `EpochStore`
wrapper maintains active status and a monotonically advancing epoch for source
and memory nodes. Candidate capture records direct dependency identifiers and
epochs for their recorded transitive ancestors. Node identities and dependency
edges are immutable after insertion. All participating capture, commit,
revocation, source-reactivation, and inspection operations share one process-local
lock. The final epoch/status validation, reverse-index registration, and cache
publication occur while this same lock is held. Revocation advances epochs and
invalidates the root and its recorded descendants before releasing that lock.

This is an implementation and mechanism test added after the original evaluation;
it is not evidence that the historical experiment implementation already had
concurrent commit protection. No existing paper, source module, or frozen run was
changed. No commit, push, public release, or publisher submission was performed
by this subtask; the parent task owns integration and synchronization.

## Results

The archived executable run is `run-01/`.

| Measurement | Result |
|---|---:|
| Named scenarios matching their prespecified expected outcomes | 13/13 |
| Named scenarios using two threads and explicit Event handshakes | 5 |
| Intentionally unsafe named controls producing a live stale entry | 2/2 |
| Enumerated single-writer/single-revoker event orders | 8 |
| Atomic orders matching the reference acceptance and final live state | 3/3 |
| Unsafe orders explored | 5 |
| Unsafe orders exposing the expected stale-publication counterexample | 2/5 |
| Behavioral unit tests | 8/8 |
| Model calls / API cost | 0 / USD 0 |

The named cases are: retrieval then revocation before commit; revocation in an
unsafe check/publication gap; revocation in an unsafe registration/publication
gap; attempted revocation while the atomic commit holds the lock after its check;
the same attempt after its dependency registration; committed two-level memory
followed by source revocation; source revoke/reactivate with an old candidate
rejected and a newly captured candidate accepted; two-input candidates with
either input revoked; a two-input candidate with only an independent source
revoked; a candidate whose intermediate memory is directly revoked; a candidate
whose intermediate memory is invalidated by ancestor-source revocation; and an
eligible no-revocation baseline.

The two unsafe controls expose distinct windows. In the first, validation
succeeds, revocation completes, and later registration/publication installs a
live stale entry. In the second, registration succeeds, revocation finds that
registered node but there is no cache entry yet, and a later unprotected
publication installs a live stale entry. The existing `SemanticCache.lookup`
returns that entry in both controls. Protecting validation alone, or protecting
registration alone, is therefore insufficient in this setup.

For each atomic in-flight control, the raw trace orders the revocation attempt
before publication and the completed revocation after publication. The writer
finishes under the lock, then revocation finds and invalidates its registered
memory. The retrieval-before-revocation case rejects the candidate instead.
In the ABA case, reactivation makes the source active again but advances its
epoch, so the old candidate is rejected while the fresh candidate is usable.

## Oracles, controls, and schedule accounting

The independent stale-entry oracle scans published entries' forward input edges
backwards and compares their captured epochs with current node states. It does
not call the implementation's eligibility predicate, reverse index, or descendant
traversal. Two mutation controls demonstrate that it detects (1) a deliberately
empty descendant traversal and (2) eligibility forced true after source
revocation/reactivation. A diamond-graph test independently checks the exact
affected set and preservation of the unrelated memory. Rejected, missing,
already-revoked, and empty dependencies cannot publish through the tested API.

The finite enumeration places one atomic revocation into every position of an
otherwise ordered writer sequence. For the atomic protocol the writer has
`capture, commit`, giving three orders. The unsafe control has
`capture, check, register, publish`, giving five orders. The reference accepts
publication only when publication precedes revocation; since every enumerated
order eventually revokes the sole source, the reference final live-memory set is
empty. Each event has a recorded state snapshot, and atomic schedules additionally
check that no externally visible intermediate state contains a stale live entry.
The unsafe counterexamples are `capture, check, revoke, register, publish` and
`capture, check, register, revoke, publish`.

The 13 named cases and eight finite orders overlap. They must not be pooled as
21 independent observations, used to estimate an operational failure rate, or
treated as independent natural concurrency samples. The unit tests execute the
same fixtures as verification; their repeats are not new experimental samples.
No timing or throughput conclusion is drawn. Event waits and worker joins have
bounded timeouts solely to detect a broken test; there are no sleep-based races.

## Reproduction and archived evidence

```sh
python3 -B -m unittest tests.test_commit_epoch_probe -v
python3 -B scripts/commit_epoch_probe.py --outdir notes/reviews/evidence/2026-11-25-camera-ready/commit-probe/NEW-RUN-DIRECTORY
```

The output directory must not already exist. The script reserves it before
execution and refuses overwrite; the behavior is itself tested. A failed run
records a `failure.json` and retains its reserved directory. Use a new directory
for a deliberate rerun. `run-01/named_scenarios.jsonl` and
`run-01/schedules.jsonl` contain raw per-case events, states, expected outcomes,
and verdicts. `run-01/manifest.json` records UTC time, Python/NumPy versions,
baseline commit, model-call count, cost, and source hashes. `run-01/checksums.json`
covers the original four generated evidence files. The CLI stdout/stderr were
then added as `command.stdout.txt` and `command.stderr.txt`; the complete session
inventory is `artifact-sha256.json` beside this report. `unit-tests.txt` is the
captured verification log. Initial targeted tests also passed before the
archived run; the captured repeat adds a raw log, not an independent result.

Python 3.12.3 and NumPy 2.5.2 were already available. The documented repository
`.venv/bin/python` path did not exist: the preliminary `ls` check returned exit
code 1. The available `python3` interpreter was used without installing packages.
There were no scenario failures, test failures, model calls, or external costs.
Post-run verification initially treated exit code 1 from `git diff --no-index
--check /dev/null NEW_FILE` as a failure. Both commands emitted no whitespace
diagnostics; for this no-index comparison, exit 1 reports that the new file
differs from the empty file. The initial `verification.json` is preserved, and
`verification-final.json` records the corrected interpretation plus an explicit
trailing-whitespace scan. This verification-script assertion did not change or
rerun the mechanism experiment.

| Input / source | SHA-256 |
|---|---|
| `scripts/commit_epoch_probe.py` | `8207f427c459eb79d699975fe8ffff19d0d74384b6461f41aa0252722bf718cb` |
| `scripts/state.py` | `b387439a3ad4a5f3e0a2fb9271665d81a153ed85a4b2bad45521ad4f5b760008` |
| `tests/test_commit_epoch_probe.py` | `f582823ce01fb0af4b6e666d8aecb5d646bc7a4de3407b2af256fabe9a8d3868` |

## Remaining boundaries

The evidence is restricted to one process, one participating writer and revoker,
a shared lock, complete recorded dependencies, fixed synthetic content, and the
listed event orders. It does not measure generation semantics, semantic
dependency completeness, alternative evidential support, recovery quality,
distributed consistency, crash recovery, durability, fairness, lock contention,
latency, or throughput. Cache access outside the wrapper is not protected by this
protocol. It does not make an answer already emitted to a user retractable.
Epoch/state changes and all publication paths must participate in the protocol;
wrapping an uncoordinated external source in an unrelated local transaction would
not establish the tested ordering. Invalidation is conservative over recorded
inputs and does not mean that the text's factual proposition is false.

Suggested bounded manuscript wording:

> In an additional zero-model single-process probe, we wrapped the existing
> provenance graph and semantic cache with a shared commit/revocation lock and
> epoch validation. Thirteen controlled scenarios matched their expected outcomes.
> All three enumerated atomic event orders matched the reference; two of five
> unprotected orders exposed stale publication. The probe covers retrieval-time
> revocation, source reactivation, and recorded derived-memory dependencies, but
> does not evaluate distributed serving or workload throughput.
