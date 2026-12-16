# PsychMetal

Native Metal stimulus presentation for Apple silicon Macs with MATLAB, Octave and Python interfaces, and for iPhone/iPad with Python. Uses supported Screen-style argument formats; it is not a complete Psychtoolbox replacement. No OpenGL or Vulkan presentation backend is used.

## Current version: 0.12.0

- [Installation, build instructions and demos](PsychMetal-0.12.0/README.md)
- [Release notes](PsychMetal-0.12.0/RELEASE-0.12.0.md)
- [PROPixx fast modes (480 and 1440 Hz)](PsychMetal-0.12.0/PROPIXX.md)
- [Calibration profiles and visual angle](PsychMetal-0.12.0/CALIBRATION.md)
- [Setup and readiness reports](PsychMetal-0.12.0/PREFLIGHT.md)
- [The frozen API](PsychMetal-0.12.0/API-FREEZE.md)
- [Movies, recording and playback](PsychMetal-0.12.0/MOVIES.md)
- [Audio, interruptions and online buffer refilling](PsychMetal-0.12.0/AUDIO.md)
- [Displays, capture and presentation](PsychMetal-0.12.0/DISPLAY-MODES.md)
- [HDR / EDR](PsychMetal-0.12.0/HDR.md)
- [GPU image-processing pipelines](PsychMetal-0.12.0/IMAGING.md)
- [Standalone Metal movie export](PsychMetal-0.12.0/OFFSCREEN-EXPORT.md)
- [Porting a Psychtoolbox program](PsychMetal-0.12.0/PTB-PORTING.md)
- [Changelog](PsychMetal-0.12.0/CHANGELOG.md)
- [Validation and hardware limitations](PsychMetal-0.12.0/VALIDATION.md)

Version 0.12.0 freezes the public interface as a candidate for 1.0 and adds
portable calibration profiles with exact degree/pixel conversion, setup reports
that gather what PsychMetal knows about the display and the frames shown, and
the PROPixx QUAD4X (480 Hz) and QUAD12X (1440 Hz) modes, in which each Flip is
one sub-frame and every sub-frame's onset is reported. PsychMetal does not
include VPixx's library; it loads an installed copy when a command needs the
projector. The PROPixx sub-frame order and delay have not yet been measured on
a projector.

[Download PsychMetal 0.12.0](https://github.com/keiths0/PsychMetal/releases/tag/v0.12.0).
Previous release: [PsychMetal 0.11.0](https://github.com/keiths0/PsychMetal/releases/tag/v0.11.0), which added
rotation to every drawing command and transforms.

Mac MATLAB/Octave binaries, source and demos are included in the release ZIP.
A Python ARM64 Mac wheel, iOS device/simulator wheels and source archive are
separate release assets. The supplied Octave binary uses Octave 11.3 libraries
requiring macOS 26; MATLAB/Python target macOS 14+. Software checks and the
user's functional phone checks do not establish physical timing or complete
GPU/codec/device acceptance. See the validation record above. GitHub publication,
PyPI publication and App Store submission are separate actions.

## Previous releases

Version 0.11.0 ([release](https://github.com/keiths0/PsychMetal/releases/tag/v0.11.0), [changelog](PsychMetal-0.11.0/CHANGELOG.md)) added rotation to every drawing command and transforms (Translate, Rotate, Scale, PushMatrix, PopMatrix), listed the displays, and made an audio interruption an error.

Version 0.10.1 ([release](https://github.com/keiths0/PsychMetal/releases/tag/v0.10.1), [changelog](PsychMetal-0.10.1/CHANGELOG.md)) added relative-linear HDR/EDR, reusable GPU image-processing pipelines and online audio buffer refilling, with matching Mac and phone demos.

Version 0.10.0 ([release](https://github.com/keiths0/PsychMetal/releases/tag/v0.10.0), [changelog](PsychMetal-0.10.0/CHANGELOG.md)) added movie playback with audio, stimulus recording and standalone Metal movie export, plus analytic arcs, movie preload/conversion and phone recording/replay/export controls.

Version 0.9.0 ([release](https://github.com/keiths0/PsychMetal/releases/tag/v0.9.0), [changelog](PsychMetal-0.9.0/CHANGELOG.md)) introduced native audio across Mac and iPhone/iPad: scheduled playback, sample-timed amplitude modulation, microphone recording, voice-key detection and live input monitoring. It also updated GPU polygon rendering and simplified presentation APIs.

Version 0.8.1 ([release](https://github.com/keiths0/PsychMetal/releases/tag/v0.8.1), [changelog](PsychMetal-0.8.1/CHANGELOG.md)) fixed first-launch phone sharing and menu recovery, hid diagnostic tools when Diagnostic mode is off, improved Python cancellation and argument validation, and added MATLAB/Octave environment export and recent-frame snapshots.

Version 0.7.1 ([release](https://github.com/keiths0/PsychMetal/releases/tag/v0.7.1)) optimized readback and introduced the phone gallery and timing reports. Its source is preserved at the release tag.

Version 0.7.0 ([release](https://github.com/keiths0/PsychMetal/releases/tag/v0.7.0), [changelog](PsychMetal-0.7.0/CHANGELOG.md)) introduced the iPhone/iPad Python port, reusable GPU carriers and masks, touch events and the draggable Gaussian array.

Version 0.6.0 ([release](https://github.com/keiths0/PsychMetal/releases/tag/v0.6.0), [changelog](PsychMetal-0.6.0/CHANGELOG.md)) added linear-light drawing, 10-bit frames, text, polygons, clipping, offscreen targets, queued presentation and input event timestamps.

Version 0.5.1 ([release](https://github.com/keiths0/PsychMetal/releases/tag/v0.5.1), [folder](PsychMetal-0.5.1/README.md), [changelog](PsychMetal-0.5.1/CHANGELOG.md)) added frame readback (`GetImage`) and a faster upload of uint8 textures.

Version 0.5.0 ([folder](PsychMetal-0.5.0/README.md), [changelog](PsychMetal-0.5.0/CHANGELOG.md)) added the Python interface on the same native engine as MATLAB and Octave, and `DrawTextures`.

Version 0.4.3:

- [Download the 0.4.3 release](https://github.com/keiths0/PsychMetal/releases/tag/v0.4.3)
- [Installation, demos and build instructions](PsychMetal-0.4.3/README.md)
- [Validation and timing limitations](PsychMetal-0.4.3/VALIDATION.md)

The final Octave build of 0.4.3 passed all 151 inventory checks across 49 commands and 10/10 repeated-open/first-stimulus checks on the tested display. The supplied Octave binary links Homebrew Octave 11.3.0; other installations may require rebuilding.

Add only one version folder to your host path, not its tests/mock subdirectory. Restart Octave/MATLAB before switching native builds after opening graphics.

## History and comparisons

The 0.4.3 changelog retains 0.4.1's demo/signature fixes, included in the published 0.4.2 package. Historical version folders and [development reports](docs/) remain available; their measurements and implementation descriptions refer to their original versions. Optional Psychtoolbox comparisons are in [comparisons/](https://github.com/keiths0/PsychMetal/blob/v0.7.1/PsychMetal-0.7.1/comparisons/).

## License and citation

[MIT license](LICENSE). See [CITATION.cff](CITATION.cff). Original demo attribution is retained in the source.
