# Additive camera-ready evidence

Source commit: `0f67c042a504c701e3e9858a8c7e30a43829e818`. This bundle contains only the new constructed mixed-content
probe, the controlled commit/revocation probe, and the completed random-binding writer
control. The original paper results retain their existing frozen reviewer archive;
they are not recreated or relabelled by this additive bundle.

Offline verification (Python 3.10+ and compatible NumPy; tested with Python 3.12.3):

    python3 -B tools/verify_camera_ready_evidence.py --root . \
      --private-facts evidence/private-facts-subscription --report NEW-verification.json

The report path must be new. Verify payload integrity with
`shasum -a 256 -c SHA256SUMS`. No provider, credential, network or raw CLI receipt is
required. verification.json records the packager's check of these exact portable files.
This is an offline recomputation bundle, not a live-generation runner. Full provider
adapters are not included. The two private-fact reports under docs/ describe the
completed 400-receipt technical audit, cost scope and three earlier authentication
failures; raw provider receipts remain outside this portable bundle.

The mixed-content graphs are nine depth/fan-in configurations of one constructed
scenario plus one capture-omission control, not new independent attacks or production
topology evidence. The claim-support comparison is oracle-assisted. The 13 named
commit cases and eight finite event orders overlap; they are not 21 independent
observations or a distributed-concurrency guarantee.

Private-fact campaign `private-facts-20261125-v4` has 200 constructed entities and
400 scored writer outputs. Its sole automatic endpoint is exact case-sensitive opaque
token occurrence, including negated mentions; it is not semantic endorsement,
correctness, truth verification or human annotation. The authoritative assignment was
withheld from the writer. The deterministic extraction baseline is preserved by
construction. Original three failed authentication campaigns remain in the project
history and contribute no valid writer observations; this bundle includes only the
successful campaign's sanitized observations, fabricated fixtures/keys and its current
content-addressed snapshot. LATEST.json is selected by observation equality, not mtime.
Blank human-review fields remain blank. No original paper semantic label is replaced.

The copied observations contain sanitized output and receipt hashes, never raw CLI
stdout/stderr, account status, environment variables, tokens or local account paths.
Known recorded costs sum to USD 0.3848680000000000051; this is the
recorded API-equivalent meter, not an independently verified subscription invoice.
