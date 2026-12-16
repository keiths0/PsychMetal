# PsychMetal 0.12.0

A step toward 1.0, excluding stereo and vendor-device integrations other
than the [PROPixx fast modes](PROPIXX.md). [Release notes](RELEASE-0.12.0.md).
New [portable calibration profiles and visual-angle geometry](CALIBRATION.md)
and [explicit setup/readiness reports](PREFLIGHT.md) build on the existing
Metal, display and input discovery. The [API is frozen as a candidate for 1.0](API-FREEZE.md). See [API/acceptance policy](API-POLICY.md),
[roadmap](ROADMAP-1.0.md) and [validation](VALIDATION.md).
New demo: a rotating, expanding, contrast-reversing checkerboard with log or
linear ring spacing (`PsychMetalCheckerboardDemo`, `python/checkerboard_demo.py`,
the phone's Rotating checkerboard).
New: [PROPixx fast modes](PROPIXX.md), QUAD4X (480 Hz) and QUAD12X (1440 Hz):
draw and flip each sub-frame, and PsychMetal packs them and reports every
sub-frame's onset (`ProPixx`, `ProPixxTimes`; the propeller demo,
`PsychMetalPropellerDemo`, `python/propeller_demo.py`). Not yet run on a projector.


Native Metal presentation and Core Audio sound, shared by MATLAB, Octave,
Python and the iPhone/iPad app. The 0.7.1 App Store submission's source is at
tag v0.7.1.

Introduced in 0.10.1: [relative-linear HDR/EDR](HDR.md), [prepared GPU
image-processing chains](IMAGING.md) and [online PCM buffer refilling](AUDIO.md#online-pcm-refilling-0101).

Introduced in 0.10.0: frame-indexed movie playback, movie audio, stimulus recording,
and analytic arcs. An opt-in virtual recording clock supports Flip loops and
generated audio, queued/native playback and standalone offscreen export;
see [MOVIES.md](MOVIES.md).

Introduced in 0.9.0: audio. Sounds start and stop on the sample nearest a GetSecs time
or a queued frame's projected presentation, can be amplitude-modulated on the
same clock, and are reported with the times they played. Input records on exact
samples, with a one-shot voice key and a live monitor. See [AUDIO.md](AUDIO.md)
and two new demos: a live spectrogram with a recorder (`python/audio_demo.py`,
`PsychMetalAudioDemo.m`) and phase and frequency matching between a flickering
blob and a modulated tone (`python/modulation_match_demo.py`,
`PsychMetalModulationMatchDemo.m`). Both are in the phone app. Audio times are
the times the system reports; they have not yet been measured on hardware.

Also included: native environment metadata and JSON export through all three
Mac interfaces, and native captured-scene timeline playback through all three
interfaces, with keyframes and live parameter updates; see
[TIMELINE.md](TIMELINE.md). Reusable analytic Gaussian/ellipse/annulus/
raised-cosine masks are in [GPU-MASKS.md](GPU-MASKS.md); masked still images and
draggable Mac/phone demos in [MASKED-IMAGES.md](MASKED-IMAGES.md); custom
fragment programs and the shared spiral demo in
[CUSTOM-SHADERS.md](CUSTOM-SHADERS.md). The phone app retains timing reports and
matching environment metadata locally, with an explicit system Share sheet.
Movie playback and stimulus recording are included; see [MOVIES.md](MOVIES.md). Broader GPU/device acceptance remains required;
see VALIDATION.md.

```python
import psychmetal as pm
print(pm.environment_report())
pm.export_environment_report('psychmetal-environment.json')
```

```matlab
report = PsychMetal('Environment');
PsychMetal('ExportEnvironment', 'psychmetal-environment.json');
```

Environment collection requires no open window. Both accept an optional window
handle to include presentation configuration and diagnostics; that can wait for
GPU work, so collect it outside the stimulus loop. JSON export creates a new file.

Build the Mac modules with `make all PYTHON=$(which python3)`, where that
Python is an ARM64 one (`python3 -c "import platform; print(platform.machine())"`
prints `arm64`), then `make test PYTHON=$(which python3)`. The build compiles
the built-in shaders with Xcode's Metal compiler; with Xcode 26 or later install
it once with `xcodebuild -downloadComponent MetalToolchain`. Current local builds
are ARM64: MATLAB/Python target macOS 14+, Octave uses the installed 11.3
libraries requiring macOS 26. The phone build requires this version's device and
simulator wheels; no earlier-version wheels are copied into this tree. Generated
Xcode projects are build outputs, not source files. See phone/README.md for
rebuilding.

Further API documentation is in AUDIO.md, GPU-STIMULI.md, DISPLAY-MODES.md,
DISPLAY-LINK.md and READBACK.md.

Introduced in 0.10.0: [standalone Metal movie export](OFFSCREEN-EXPORT.md) renders
without a presentation window, using the same drawing engine. Physical GPU/codec
coverage remains limited; see VALIDATION.md.

Additional 0.10.0 features: bounded movie lookahead
and full preload (`PrepareMovie` / `prepare_movie`), all-intra conversion
(`TranscodeMovie` / `transcode_movie`), keyframe spacing and reported A/V offsets,
private static textures, direct float32 uploads on compatible GPUs, confirmed
startup without a fixed one-second delay, and Mac audio device recovery.
Movie buffering, conversion and offsets are in MOVIES.md, texture storage in
GPU-STIMULI.md, display capture in DISPLAY-MODES.md and audio recovery in
AUDIO.md. Release notes and validation records of earlier versions are in their
own release folders and in the repository's history.
