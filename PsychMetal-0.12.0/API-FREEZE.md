# 0.12.0 API candidate freeze

The public interface was frozen for validation on 18 October 2026 and is
released with 0.12.0 as a candidate for 1.0. It is a compatibility baseline, not
a 1.0 commitment or a declaration of physical timing accuracy. New features pause during this freeze. Bug fixes may
continue when they preserve this contract, with regression tests.

## What is frozen

[API-CONTRACT.json](API-CONTRACT.json) contains the reviewed declaration inventory:
135 top-level Python exports, 127 MATLAB/Octave dispatcher commands and 11 public
functions in the `calibration` and `readiness` namespaces. It records Python
parameter names, order, positional/keyword restrictions and defaults; function
documentation; MATLAB `Command?` help, option names and standalone helper entry
points; shared stimulus/mask recipe options/defaults; and calibration/readiness
schema-1 field names. Conservative drift guards also cover the native records
backing public diagnostics, input, audio and movie reports, plus error/warning
identifiers; these do not promise a C++ ABI. Every dispatcher command has a
Python counterpart.

`tests/test_api_freeze.py` detects changes to those declarations without loading
a native module or opening a display. It is part of the regression runner. It
has no automatic baseline-update mode. Signatures cannot establish behavioral
compatibility: existing inventories, scripted native/front-end parity tests,
error fixtures and physical acceptance remain necessary. Native internal C++
interfaces and `_`-prefixed Python names are implementation details. Demos and
private support modules are not stable application interfaces. The public setup
names are explicitly listed in their modules' `__all__`; imported utility names
inside those modules are not API.

## Common behavioral contract

- One presentation window per process. Offscreen/export targets have their own
  documented restrictions. Handles belong to the session that created them;
  retain no handle across close/reopen. Closing audio invalidates its sounds.
  An already submitted draw retains its resource snapshot; closing/replacing a
  user handle does not change that submitted draw.
- Screen coordinates use render pixels, origin at top left, x right, y down.
  Rectangles are `[left, top, right, bottom]`. Image arrays use height then width;
  batches use one column per object (rectangles 4xN, positions 2xN, RGB/RGBA 3/4xN).
  Native rendering/storage may copy or convert image data.
- SDR colors default to 0..255; ColorRange/ color_range changes numeric drawing
  units. HDR uses relative-linear floating-point Display-P3: 1 is SDR reference
  white. Headroom is not a measured luminance and is not a guarantee that two
  large values remain visibly distinguishable. See HDR.md for supported paths.
- GetSecs timestamps are monotonic seconds within the local session's host clock;
  wall clock, movie-relative time and export virtual time are not interchangeable.
  Flip's first two results can be predictions. Confirm actual presentation using
  status and positive presentation timestamps, not the returned prediction alone.
  Flip returns five values: projected vbl, projected onset, return time, missed
  deadline measure, slipped refreshes. Immediate flips use zero for missed.
- Presentation statuses: 0 confirmed, 1 dropped, 2 pending, 3 GPU error, 4 no
  drawable. Only adjacent confirmed rows with positive finite timestamps count
  toward measured cadence. Reports describe the recorded workload. Display
  presentation is not proof of emitted-light onset; audio latency is the device's
  reported model, not proof of acoustic onset. Readback/diagnostics can add work.
- Invalid arguments raise an error; exact error prose is not a stable interface.
  Python engine/wrapper validation uses PsychMetalError; setup helpers use
  ValueError for invalid data, filesystem exceptions for I/O, and RuntimeError
  for a strict preflight that requires review. MATLAB/Octave raise errors. There
  is no automatic recovery that converts failed timing into confirmed timing.
- Profile schema 1 validates exact fields, axis-specific geometry and exclusive
  gamma/LUT transfer data. Angles are degrees; lengths are millimeters; geometry
  offsets differ from centered extents. Profiles apply only to matching SDR
  render dimensions. Saves create new files and refuse replacement.
- Readiness schema 1 uses pass/warn/fail/unknown checks and overall
  pass/needs-review/fail. Unknown measurements remain unknown (null in exported
  JSON; unmeasured numeric MATLAB fields may be NaN in memory). Physical
  verification flags remain false. Access fields by name, not order or count.

## Deliberate interface differences

| Python | MATLAB/Octave |
| --- | --- |
| `None` for an omitted/default argument | `[]` where the command permits a default |
| snake_case functions and keyword options | case-insensitive commands; extended OpenWindow options in a struct |
| zero-based key and movie/draw indices | one-based key and movie/draw indices at the public wrapper boundary |
| dictionaries; NumPy arrays | structs; matrices |
| `open_window` tuple also supports a context manager | explicit OpenWindow/Close with caller cleanup |
| `open_export` convenience function | OpenWindow options with exportSize |
| `frame_stats` | standalone PsychMetalFrameStats |
| `calibration` namespace | standalone PsychMetalCalibration action dispatcher |
| `readiness.collect` and pure `readiness.assess` | standalone PsychMetalPreflight collector |
| `run`, `start`, `stop` | interpreter/app host loop is managed differently |
| concurrent `update_timeline` | no equivalent dispatcher command |
| `read_wav` convenience reader | use host file-reading facilities |
| `propixx_times` frame and sub-frame columns from 0 | `ProPixxTimes` frame and subFrame columns from 1 |

Host scalar coercions also differ: general Python numeric wrappers accept
Python/NumPy booleans as 0/1 where MATLAB often requires numeric values. The new
setup helpers and statistics discard/IFI checks are stricter; calibration extent
is a Python bool while MATLAB also accepts numeric 0/1. The freeze preserves
these explicit host differences rather than promising identical object types.

Do not translate every numeric column by adding one. Only documented index
columns change origin; timeline parameter codes, frame/sample times, seeds and
status codes keep their documented values. Stimulus/mask recipes are immutable
numeric values with shared native validation. See TIMELINE.md, MOVIES.md,
GPU-STIMULI.md, GPU-MASKS.md, AUDIO.md and IMAGING.md for operation-specific units,
option dictionaries, matrix direction, ownership and timing limitations.

## Changing the baseline

A correction that changes accepted calls, defaults, outputs, units or meaning
requires a written compatibility decision, migration guidance and a regression
fixture before manually editing the relevant baseline entries. Changes to help
or docstrings are also flagged for review; not every wording edit is a breaking
change. Do not regenerate the whole baseline merely to make the test pass.
After 1.0: patch releases preserve API, minor releases add compatible features,
and incompatible changes require a major release. Deprecations name a replacement
and removal version. No change here authorizes publication or modifies 0.11.0.

## Additions after the freeze

**PROPixx fast modes, 6 November 2026.** `propixx` / `ProPixx` and
`propixx_times` / `ProPixxTimes` were added at the author's request, and on
16 November `propixx_status` / `ProPixxStatus`, `propixx_wake` / `ProPixxWake`
and `propixx_sleep` / `ProPixxSleep`, with the
propeller demo and `tests/test_propixx.py` / `tests/test_propixx.m`. The change
is additive: no existing call, default, output or unit changed. Two existing
behaviours are new only inside the mode, which did not exist before: drawing
commands given the window draw into the current sub-frame (and `Rect`,
`WindowSize` and `OpenOffscreenWindow`'s default size are a sub-frame's), and
`Flip` ends a sub-frame. Outside the mode nothing differs. The baseline entries
for the ten new names, the two new help topics, `propixx`'s docstring and
`open_offscreen_window`'s docstring (one sentence on the mode) are the only
differences between the old and new API-CONTRACT.json, checked entry by entry
before it was written. See PROPIXX.md.

## Audit findings resolved before the freeze

The review scope and findings are recorded in [API-AUDIT.md](API-AUDIT.md).

Corrected the Python zero-copy claim; made setup namespace exports explicit;
rejected non-scalar calibration schema versions and normalized valid numeric
schema 1 to JSON; validated malformed readiness metadata; retained independent
readiness snapshots; aligned whole render-dimension checks; and fixed statistics
validation for discard/IFI, history lengths and nonpositive confirmation times.
Duplicate-timestamp histories yield unknown achieved rate instead of division by
zero. Refresh-gap rounding now matches MATLAB at half-refresh ties; omitted/None
Python discard and MATLAB [] both use zero. No native rendering/presentation algorithm was changed in this audit.

The remaining acceptance and release gates are in ROADMAP-1.0.md and
VALIDATION.md. A declaration inventory is not an exhaustive proof of every
implementation path or a substitute for hardware validation.
