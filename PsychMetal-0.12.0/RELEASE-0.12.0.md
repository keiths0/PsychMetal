# PsychMetal 0.12.0

A step toward 1.0: the public interface is frozen as a candidate, and the
additions are calibration profiles, setup reports and the PROPixx high-speed
modes. The details are in CHANGELOG.md; what was checked, and what was not, is
in VALIDATION.md.

## What changed

- **API frozen as a 1.0 candidate.** API-CONTRACT.json lists every public
  Python export (135), MATLAB/Octave command (127) and setup function (11), with
  names, argument order and defaults, and the tests fail if any of them drifts.
  Changes from here are bug fixes or additions that leave existing calls alone
  (API-FREEZE.md).
- **Calibration profiles and visual angle.** A profile records what you
  measured: screen size in pixels and millimetres, viewing distance and gamma.
  It saves to JSON that MATLAB, Octave and Python all read, and converts
  degrees to pixels and back exactly for a flat screen, axis by axis
  (CALIBRATION.md). PsychMetal does not measure any of these itself.
- **Setup reports.** `pm.readiness.collect` / `PsychMetalPreflight` gathers what
  PsychMetal already knows about the display, the GPU, startup and the frames
  shown so far into one report, each item marked pass, warn, fail or unknown
  (PREFLIGHT.md). It draws nothing and changes nothing. A pass is not a
  physical timing certificate.
- **PROPixx fast modes.** `PsychMetal('ProPixx', w, 4 or 12)` /
  `pm.propixx(w, 4 or 12)` makes each Flip one sub-frame of a 480 Hz (QUAD4X)
  or 1440 Hz (QUAD12X) frame. You draw and flip each sub-frame as usual;
  PsychMetal packs them in VPixx's order and reports every sub-frame's projected
  onset, with dropped frames marked (`ProPixxTimes`). `ProPixxStatus`,
  `ProPixxWake` and `ProPixxSleep` reach the projector without a window.
  PsychMetal does not include VPixx's library: it loads your installed copy of
  libdpx when a command needs the projector (PROPIXX.md says where it looks).
  Packing and bookkeeping are tested; the order and the 2-refresh delay have not
  yet been measured on a projector.
- **New demos.** A rotating, expanding, contrast-reversing checkerboard in all
  three languages and on the phone (`PsychMetalCheckerboardDemo`), and a
  propeller demo that draws the same motion at 1440, 720, 480, 240, 120 and
  60 Hz on a PROPixx (`PsychMetalPropellerDemo`).
- **Corrections.** Frame statistics: discarded frames, nonpositive confirmation
  times and repeated timestamps are handled correctly, and Octave before 9 no
  longer stops on an empty set of intervals. The MATLAB/Octave HDR opening
  message no longer calls an HDR window 10-bit SDR. `ProPixxStatus` no longer
  mistakes Psychtoolbox's placeholder `Datapixx.m` for VPixx's MEX.

## Compatibility

A program written for 0.11.0 runs unchanged: everything new is an addition.
Requirements are as for 0.11.0: Apple silicon and macOS 14 or later for MATLAB
and Python, macOS 26 for the supplied Octave 11.3 binary, iOS 15 for the toolbox
wheels and iOS 17 for the phone app. The PROPixx modes need a PROPixx and
VPixx's software (libdpx); everything else runs without them. Add only this
version folder to the MATLAB/Octave path.

GitHub publication, PyPI upload and App Store submission are separate actions.
