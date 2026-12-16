# Explicit setup and readiness reports

OpenWindow already identifies the selected render surface, creates Metal resources,
checks backing dimensions and confirms two background presentations. Environment,
Diagnostic, HDRInfo, LinkInfo and KbQueueStatus expose different parts of the setup.
These are device/OS reports and observed software behavior, not measurements of
emitted light or sound. The environment query records OS/GPU/engine/interpreter
metadata; it is not an exhaustive CPU/GPU benchmark or photometric assessment.

New helpers consolidate those reports without drawing additional frames, starting
queues, changing modes, opening audio or exporting anything automatically:

```python
report = pm.readiness.collect(w, profile=p, min_samples=60, discard=60)
pm.readiness.save(report, 'preflight.json')  # explicit, new file only
```

```matlab
report=PsychMetalPreflight(w,p,struct('minSamples',60,'discard',60));
```

Call outside a timed trial: Diagnostic can drain outstanding GPU work. No per-frame
metadata capture is installed. Omit profile/p to omit calibration checking; omit
window/w (or []) for environment-only information. Python assess(environment,
diagnostic,ifi=...,profile=...,keyboard=...) also accepts explicit records for
analysis without hardware access.

Checks have four states: pass, warn, fail, unknown. Report schemaVersion is 1.
softwareReadiness is fail for observed failures; needs-review for warnings or
missing evidence; otherwise pass. strict=True / struct('strict',true) requires
all software checks to pass. A short run, missing queue or unapplied transfer
profile is not quietly certified. Geometry-only profiles do not establish
photometric calibration. Both physicalTimingVerified and physicalCalibrationVerified
are always false: this tool makes no external measurement.

Checks cover Metal availability, debugger attachment, startup confirmations,
render dimensions, readback timing overhead, cadence, supplied profile dimensions
and whether its gamma/table is active, and response-queue timestamp source/overflow.
The queue is only checked if it is already running; permission prompts must be
handled separately before a fullscreen trial. Hardware-event timestamps exclude
unknown keyboard scan/transport delays. Fallback polling is reported as a warning.

Cadence compares adjacent confirmed presentation times to the session's expected
IFI; gaps over 1.5 refreshes or below .5 refreshes and reported failures are flagged.
At least minSamples confirmed rows and minSamples-1 adjacent intervals are needed.
Pending/missing timestamps cannot produce a pass. The check describes that workload
only: later uploads, movie recording, temperature or system activity can change it.

Explicit blank-frame test (opens/closes a window, with one second or at least
60 frames of warm-up before the measured run):

```matlab
report=PsychMetalReadinessTest(5);
```

```bash
PYTHONPATH=python python3 python/readiness_demo.py --seconds 5 --output preflight.json
```

Without a profile or running response queue, needs-review is the expected result,
not a crash. Evaluate the individual checks. Repeat with the actual experiment's
workload; a blank-frame pass is not a throughput guarantee. Audio/video latency
reports cannot replace a microphone and photodiode on a common acquisition clock.
A webcam recording may expose gross offsets, but its own capture/exposure and
A/V timing must be characterized before using it for precision validation.

If audio is already open, preflight includes AudioStatus and its reported input/
output latency, route and timing validity. Lost audio events or clipping fail
that check; an untimed route produces a warning. It never opens audio merely
to inspect the computer, and it does not convert reported latency into a claim
of physically synchronized sound/light.
