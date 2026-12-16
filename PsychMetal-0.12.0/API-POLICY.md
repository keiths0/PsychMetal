# Contract and acceptance work toward 1.0

0.12.0 remains development software. Stereo and vendor-device interfaces are
explicitly excluded from this scope. 1.0 is not declared by these documents.

The 0.12.0 public API candidate is now frozen for validation. See
[API-FREEZE.md](API-FREEZE.md) and the machine-readable
[API-CONTRACT.json](API-CONTRACT.json). New API features pause during this freeze;
compatible bug fixes and validation continue. This records the declaration,
default, units and ownership review; it does not certify every implementation
path or establish hardware accuracy. Shared native behavior retains its parity
and boundary fixtures. Calibration and readiness remain setup helpers outside
the timed render path.

Schema-1 calibration and preflight reports are explicit contracts. Fields are
validated; unknown measurements remain unknown and never become certifications.
Changes of meaning require a new schema or an explicit migration. Application
code must access named fields, not count fields or rely on their order.

Policy for 1.0: backwards-compatible fixes in patch releases; additive API
in minor releases; incompatible changes in major releases. Deprecations must
identify the replacement and planned removal, with migration examples. Exceptions
may stop an experiment when timing becomes invalid; they must not silently resume
with old timing claims. Published source tags and assets remain immutable.

## Software release gates

- Tests and wheel builds resolve the same immutable source commit as the release.
- All artifacts declare the selected version; clean installs are exercised for
  each advertised Python. 0.12 adds Python 3.15 to the requested wheel matrix.
- Final source/wheels, all three native Mac bindings, device/simulator builds,
  package manifests, privacy resources and installation instructions agree.
- GPU, codec or platform skips remain explicit; skipped checks do not count as
  physical acceptance. A release candidate freezes API changes while testing.

The repository's current tagged build selector and artifact checks are foundations;
automatically gating publication on the entire same-commit acceptance suite remains
pending. 

## Physical acceptance matrix (pending)

Run actual workloads on 60 Hz and high-refresh/ProMotion displays, a second
monitor, iPhone/iPad, and each claimed host version. Exercise immediate/scheduled/
queued presentation, late/missing callbacks, sustained uploads, audio refill and
underflow, input event permissions/fallback, interruptions and repeated open/close.
Record hardware, OS, engine build, mode and the full timing distributions.

Live recording at 6K has a known occasional first-frame lateness in 0.11.0. Keep
live and virtual movie timing distinct. Do not remove the limit or claim it fixed
without reproducing and measuring it. Broader testing and physical light/sound
onset measurements remain outstanding. External measurements are deferred, not
replaced by system estimates or assumed from the Metal implementation.
