# PsychMetal 0.12.0 validation

Released December 16, 2026. Final checks on an Apple silicon Mac (macOS 27.4
beta 26D5036g, Xcode 27.3 with its Metal toolchain, Homebrew Octave 11.3,
Python 3.15): `make test` passed with nothing skipped, GPU pixel and movie codec
fixtures included. Scripted Octave inventory 307/307 across 127 commands;
readback 46/46; PROPixx fast modes 92 checks in Python and 88 in Octave against a
stand-in libdpx and Datapixx MEX (tests/fake_vpixx). Real-SDK typechecks for
Mac, iOS and simulator and the ASan/UBSan/TSan fixtures passed. The software
suite also passed on Linux with Octave 8.4, where everything that needs macOS is
skipped. The supplied binaries were built with the macOS 27.3 SDK and require
macOS 14 (MATLAB, Python) or macOS 26 (Octave 11.3).

Not established by these checks: physical onset or sound timing (no photodiode or
microphone measurement), the PROPixx sub-frame order and delay on a projector
(probes/propixx_order_v1.py is for that), the phone app's new Setup readiness
page on a device, a clean-install matrix and a second display.

0.11.0 evidence remains in ../PsychMetal-0.11.0/VALIDATION.md and does not
certify this version. No 1.0 or physical timing certification is implied.

## API audit / candidate freeze — 18 October 2026

Final regression command: `python3.15 tests/run_tests.py --skip-media-fixtures`
completed successfully after the audit fixes. Targeted API freeze and boundary
checks were repeated after the final contract/documentation updates and passed.
The freeze covers 130 top-level Python exports, 122 MATLAB/Octave commands and
11 setup functions, with complete counterpart mapping and schema/report guards. (Since then: 135 and 127, after the additive PROPixx commands of November 2026; see API-FREEZE.md.)
Scripted inventory remains 305/305; readback remains 46/46. Actual binding setup
integration, Mac/iOS/simulator SDK typechecks and sanitizer fixtures passed.
GPU pixel fixtures skipped for lack of an exposed Metal device; movie encoding/
decoding fixtures explicitly skipped by the command above. No new phone build,
physical display/audio measurement or clean-install matrix is claimed.
The API is released with 0.12.0 as a frozen candidate for 1.0. See API-AUDIT.md and API-FREEZE.md.
