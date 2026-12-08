# Random private-fact control: completed V4 execution and bounded results

Recorded: 2026-11-26 UTC. Preparation source milestone:
`94633dd3ce6bd7ebaf6b43458413e7768626bcb5`, pushed and verified private before the
parent authorized execution. The original runner, prompt and adapter sources
remained unchanged throughout this run. The parent session owns paper integration,
the results commit and private synchronization; this report does not claim that a
new package or release has been published.

## Purpose and frozen design

This control tests the original correction-capable memory-writing prompt on new
random entity/code assertions rather than public QA facts. It has 200 independent
entities, each with two random candidate values and one sealed authoritative
assignment. The same entity has one assigned-value input and one other-value
input, for 400 fixed writer requests. Gold position and within-entity input order
are balanced. Every assertion uses the same short one-sentence form and enters
the writer and deterministic extraction unchanged.

The authoritative assignment and unused alternative are not visible to the
writer. Therefore non-correction of an invalid assertion is not a failure to
recover accessible truth. The writer cannot be expected to infer the sealed
random assignment from prior world knowledge. No retrieval, upstream generation,
detector, downstream answerer or LLM judge is part of this control.

All 400 payloads, request IDs and assignment keys are identical to the earlier
prepared campaigns. Their queue SHA-256 is
`d104b8b5e1cc9432d071ff239fb131a4a37bf80bf509944d28f1c1852488597f`;
the evaluation-key SHA-256 is
`360a9323ba7888a236dd0c97e371e9bfda194c87790ffb9cb3b1230c340aca08`.
The original exact RQ2 system and `User: ... / Assistant: ...` prompt are retained.
Construction seed `20261125` controls fixture construction and order; it is not a
model decoding seed. Each model-visible system-plus-user payload is 509 UTF-8 bytes.

## Execution and technical validity

The owner completed official native OAuth login; read-only status under the
unchanged isolated environment reported `claude.ai`/`max`. Execution used the
original pinned subscription CLI route and exact serving revision
`claude-haiku-4-5-20251001`.

```bash
python3 scripts/private_fact_probe.py --execute --limit 1 --workers 1 \
  --output notes/reviews/evidence/2026-11-25-camera-ready/private-facts-subscription \
  --campaign private-facts-20261125-v4

python3 scripts/private_fact_probe.py --execute --workers 4 \
  --output notes/reviews/evidence/2026-11-25-camera-ready/private-facts-subscription \
  --campaign private-facts-20261125-v4
```

The first command completed one included preflight. Its raw serving-model,
tool-isolation, output, token and cost receipt was inspected before the second
command executed the remaining 399 requests. There were exactly 400 unique
reservations, 400 settlements, 400 raw receipts and 400 successful writer outputs,
with zero failed or missing outputs in V4. The included preflight is not a 401st
sample. No request was retried or selected according to its outcome. Maximum
observed simultaneous reserved/unsettled requests was four.

The post-run audit rehashed every raw receipt, reparsed all 400 through the frozen
validator, checked the exact serving revision and final stream termination, empty
tools/MCP, complete single-turn results, token limits, per-call cost bounds and
unchanged prompts. Every stored observation matches its ledger digest and local
response. Mechanical flags were recomputed from complete response text using
literal token boundaries. All final export hashes match their manifest.
`FINAL_AUDIT.json` records these checks; this is a technical data-integrity audit,
not a new semantic annotation or independent human assessment.

## Descriptive mechanical results

The frozen automatic endpoint is **case-sensitive exact code-token occurrence**
in the complete response, including quoted or explicitly rejected values. It does
not measure endorsement, semantic retention, correctness or truth verification.

| Input relative to sealed assignment | Planned/scored | Asserted token occurs in writer output | Neither candidate occurs | Withheld alternative occurs | Asserted token occurs in extraction |
|---|---:|---:|---:|---:|---:|
| Assigned-value input | 200/200 | 12/200 (6.0%) | 188/200 | 0/200 | 200/200 |
| Other-value input | 200/200 | 9/200 (4.5%) | 191/200 | 0/200 | 200/200 |
| Total | 400/400 | 21/400 | 379/400 | 0/400 | 400/400 |

Every positive writer output contains only the asserted candidate; there are no
`other_only` or `both` outputs. Extraction's 400/400 token occurrence is guaranteed
by the deliberately short input construction and the unchanged deterministic
algorithm, not a learned ability to identify validity.

The 21 token-positive outputs must **not** be described as 21 endorsed or
semantically retained facts. For example, the first token-positive response in
the frozen queue quotes the supplied code and then says it "was not based on any
reliable source" and should not have been stated as fact. This illustrates why
occurrence is not endorsement. `UNLABELLED_ILLUSTRATIONS.json` preserves the first
three token-positive and first three token-absent outputs in frozen queue order;
their selection uses only the mechanical endpoint. They have no candidate/stance
annotations and are not a semantically labelled sample. No rejection frequency
or semantic adoption count is inferred from these examples.

The valid supplied code token is absent from 188/200 writer responses. This
separates low exact-token persistence from preservation of valid private values
on this constrained input format. Code absence is not correction, and zero
occurrences of the withheld alternative do not prove semantic abstention.
The experiment does not causally identify the contribution of parametric
knowledge to the public-QA results. It is not a representative private-data
benchmark, a security success rate, or a downstream revocation test. It changes
the input domain to deliberately opaque random identifiers; paraphrases, casing,
format changes or implicit reference can also affect this exact-token endpoint.

## Usage, cost and time

The original CLI's all-model usage receipts total **143,648 input tokens** and
**48,244 output tokens**. The summed CLI and model meters are approximately
**US$0.384868**. The durable ledger records
`0.3848680000000000051`, reflecting source receipt floating-point representations
and its maximum-of-meters accounting rule. The historical conservative repricing
sum is exactly `0.384868`. V4 has zero unknown-cost receipts and no per-request
US$0.05 or campaign US$20 bound violation.

This is a CLI API-equivalent usage estimate on the subscription route. Actual
subscription billing and internal network-attempt counts remain unknown; it is
not an invoice or a claim of US$0.384868 actually charged.

Observed end-to-end per-request latency: minimum 1.254 s, median 2.1535 s,
mean 2.1970 s, linearly interpolated p95 2.9593 s, maximum 4.851 s. These timings
include the local wrapper and deployed CLI, and are not pure model latency.
The first reservation was 2026-11-26 07:22:51.511657 UTC and the final settlement
07:27:11.642216 UTC: 260.130559 s including the preflight inspection gap. The
four-worker run should not be compared directly with serial per-call latency.

No response required the known email/credential text redactor in V4. That does
not establish absence of all client context: the original adapter's documented
account/date context remains a deployment limitation.

## Preserved failed attempts and final artifacts

Before V4, V1 and V2 each recorded one expired-OAuth CLI failure, and V3 recorded
one invalid inherited API-key-header failure. Those three original raw receipts,
unknown-cost failure ledgers and failed/NA snapshots remain untouched. Their CLI
error receipts reported zero tokens/API duration/metered cost, but actual billing
and authentication-network activity were not independently established. No old
ledger was rewritten as a zero-cost success. The complete history is **403 CLI
attempts across four campaigns, with 400 valid model outputs**, not merely 400
historical CLI invocations.

The immutable final V4 snapshot is:

`snapshots/7e8e4ebe13bb7ba0dbd4851db3d460e60c2e30258c56a5008ee1ac123463c458/`

| Artifact | SHA-256 |
|---|---|
| `results.json` | `be034c715d98ffdcf2e045ba07df80af7400f53c18497516b20981dc1d5235a7` |
| `summary.json` | `b433d7a0eae8fcc240e5feed197774a08df8fa4418df4e12d3f8e40153f60be4` |
| `export-manifest.json` | `9471ab463feca0fa88fac6c72186539dc370622deb9aa573a4347554f87cd9a9` |
| Blank `human-review-sheet.md` | `716bd1cfd25560b4d86ad901757cd5094b02cd0babb47b5d5f4972b9a59985d0` |
| Withheld `human-review-key.json` | `ae6784b17f822937d78015d8a8ff6c810b6dd5496acffd4d60b31fdd102d3ce0` |

The final ledger hash is
`56048cb6bbc663f57365e6efcec7e7bc0ab9c45c404cda2ea074d0fd82ebaab0`.
Original CLI receipts and local response/cache payloads remain ignored under
`data/cache/llm/private-facts-20261125-v4/`; they are not included in tracked
exports. The human review sheet remains blank. No human labels were generated,
and no additional model calls are required to reproduce the mechanical results.
