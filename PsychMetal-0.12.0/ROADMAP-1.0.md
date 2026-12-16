# Toward 1.0 — non-stereo scope

This is an active development plan, not a declaration that 1.0 is ready.

Completed in 0.12.0 development:
- Portable geometry/SDR calibration profiles, schema validation and persistence.
- Exact visual-angle offsets/extents and inverse conversions, per axis.
- Explicit preflight using existing native environment, display startup,
  presentation history, response timestamp source and active audio status.
- Honest pass/warn/fail/unknown decisions; no physical certification inferred.
- Python/MATLAB/Octave tests and diagnostic-only phone source integration.
- Public API candidate audit and freeze: complete counterpart inventory,
  declaration/default drift checks, schema fields and behavioral conventions.

Software work still to finish:
- Maintain the API candidate freeze during validation; resolve any behavioral
  incompatibility with an explicit contract decision and regression fixture.
- Gate Python publication on the full acceptance suite for the same resolved
  source commit. Current tagged package/artifact guards remain in place.
- Build/test clean installs for the advertised Python matrix (now including
  requested 3.15), and document MATLAB/Octave/OS ABI combinations.
- Build fresh 0.12.0 iOS device/simulator wheels and app; review the diagnostic
  report on both orientations and keep phone navigation/recovery checks.
- Investigate/bound the known live-recording initial-frame lateness; never
  conflate intended movie timestamps with physical presentation.

Hardware work still to finish:
- High-refresh/ProMotion, second monitor, iPad and multiple host versions.
- Sustained real experiment workloads, audio/input permission and route changes.
- External light/sound measurements when instruments are available. Device
  latency estimates and webcams are not substitutes for calibrated acquisition.

Stereo and vendor-specific device integrations are excluded by Keith's request,
except the PROPixx fast modes (PROPIXX.md), which he asked for in 0.12.0.
Existing native stereo-free presentation and published 0.11.0 remain unchanged.
