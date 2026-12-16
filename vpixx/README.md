# VPixx files (placeholder)

This folder holds files from VPixx Software Tools while PsychMetal's PROPixx
support is developed. It sits beside the versioned package folders, so it
survives a new version and is never part of a release zip. Its `.gitignore`
keeps everything here except this README off GitHub: the files are VPixx's,
and nothing we have found says they may be redistributed.

## What to put here

From a VPixx Software Tools install (or VPixx's C/C++ SDK download):

- `libdpx.dylib`: the compiled library everything else wraps. pypixxlib
  carries a copy in its `lib/mac/` folder.
- The C header file(s) for libdpx: the function signatures.
- The version number of the Software Tools they came from, in a note.

Nothing else is needed. Users of PsychMetal never put anything here; they install
VPixx Software Tools the normal way.

## Why

PsychMetal reaches the PROPixx through libdpx, VPixx's C library. VPixx's
MATLAB MEX and pypixxlib are both built on it. VPixx publishes no source for
libdpx, but the library itself can be called from any language.

The engine (`PsychMetalVPixx.h`) loads libdpx at run time when a projector
command needs it, so MATLAB, Octave and Python share one implementation. The
function declarations come from pypixxlib's wrapper. The header in this folder,
once it is here, is how to check them.

## Where the engine looks for libdpx

1. `PSYCHMETAL_LIBDPX`, if set: the path to `libdpx.dylib`.
2. Python only: the copy inside an installed pypixxlib
   (`pypixxlib/lib/mac/libdpx.dylib`), found without importing pypixxlib.
3. `libdpx.dylib` in this folder: the folder beside the versioned package
   folders. In a release this path does not exist, and nothing is found
   there.
4. MATLAB only, when none of those has it: VPixx's Datapixx MEX, if it is on
   the path.
5. Otherwise the projector commands report the library missing.

So on a development Mac, putting `libdpx.dylib` here is enough for MATLAB,
Octave and Python alike. VPixx Software Tools' own install location is not
searched yet. Add it to the list once it is known.
