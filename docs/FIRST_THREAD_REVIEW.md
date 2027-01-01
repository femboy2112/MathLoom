# FIRST THREAD — independent landing review

**Reviewed head:** `0f11aa727715d12c40dc0eb44f7782eb97b7cb24` on
`codex/first-thread` (five commits ahead of the bootstrap main). Retrieved the
34 changed text files at that pinned commit, verified each Git blob SHA, and
combined them with the previously verified unchanged bootstrap tree. Direct
Git HTTPS was unavailable in the review environment due its certificate chain;
GitHub's connected repository operations supplied the snapshot.

## Reproduction

The reviewed snapshot independently passed all 79 Python tests, the nine
standalone UI-model assertions and 650 replay comparisons. The CLI preserved
the v1 Collatz digest
`d025971b8d45ca982b36e30f9c5feca560f141f3f53980e7f0ac8d95e3ada95f`,
returned 1 for seed 7/carries 1,1,2,3,4, and returned quotient 3/remainder 2
for -13 divided by -5. Catalog has 92 concrete signatures, 36 fixed IDs and
seven generic IDs. The actual browser client calls the local exact API; this
is not the old hard-coded model.

The Chromium browser suite was attempted with the existing Playwright 1.62.1
and CHROMIUM_PATH=/usr/bin/chromium. All three flows were blocked at browser
startup by a wrapper referring to the missing executable
/usr/lib/chromium/chromium. The original FIRST_THREAD.md reports a successful
browser run in a separate environment; this review does not independently
confirm its visuals, interactions, or accessibility. The browser tests are
now configured as a dedicated CI job; no CI success is claimed until observed.

## New discriminating probes

1. Independent finite holdouts: 2,000 signed exact division checks using
   a=bq+r and 0<=r<|b|, and 1,000 carry-replay comparisons against a separate
   repeated-division reference loop over random seeded positive odd integers
   and windows. No discrepancies. These are finite observations, not proofs.
2. Exact conditional normalization: (x*x-1)/(x-1) reports conditional polynomial
   x+1, retains denominator obligation, evaluates to 3 at x=2, and is undefined
   at x=1. No false total-morphism certificate.
3. **Encapsulation counterexample.** Compare the flat Collatz replay graph to a
   single formula `collatz_result(collatz_replay(n,a,k))`. Both return 1 on
   the valid five-step example; flat graph emits 16 live trace events and
   six watch findings, nested formula emits zero live trace events and no
   applicable trace watches. On invalid carry sequence (1,2), both are
   undefined; the flat graph retains four execution events including the
   accepted first transition, nested formula retains none. A formula
   `identity(collatz_replay(n,a,k))` returns the trace, but reconstructs 16
   projected events on completion (not live execution provenance) and zero
   on interruption. This is the documented root-only instrumentation
   boundary, not a defect in numerical output. It is decisive evidence for
   the next hierarchical semantic-document gate.
4. **Unsampled pole.** For 1/(x-1/3), a nine-sample plot over [0,1] returned
   defined values at every sample, including -12 at 1/4 and 24 at 3/8. The
   function is undefined at 1/3. The reviewed renderer connected adjacent
   sample points despite this missing domain information. Exact samples are
   not a certificate of connectivity or continuity.

## Review patch

- Plot response now includes connection policy: continuous-polynomial only
  for a full-domain exact polynomial certificate on the fixed-input slice,
  otherwise samples-only. The renderer displays separate sample points and
  explicitly states continuity is not established. This is intentionally
  conservative: continuous non-polynomial expressions may get scatter previews
  until interval/continuity certificates are implemented.
- Added backend unsampled-pole regression, three reproducible holdout tests,
  and a Playwright regression for point-only rendering. Python suite now
  passes **83 tests**; JS model checks and JS syntax checks passed. The new
  browser regression was not executable here; it remains a CI/real-browser gate.
- Added browser CI and the next-round plan, SECOND THREAD — WEFT.

No universal mathematical claims or production deployment readiness follow
from these observations. Local single-user execution, resource/cooperative
cancellation, public UX validation, proof system and production packaging
remain scoped work.

## Acceptance judgment

FIRST THREAD is a materially successful vertical slice, suitable for merging
as an experimental public-repo baseline, not for declaring 1.0 or claiming
public usability proven. The next stage should focus on reuse and semantic
transparency over indiscriminate primitive count expansion.
