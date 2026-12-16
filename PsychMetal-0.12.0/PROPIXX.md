# PROPixx fast modes (0.12.0)

A VPixx PROPixx takes a 1920 x 1080 picture at 120 Hz and can show it faster by
showing parts of it in turn:

- **QUAD4X**, 480 Hz: the four 960 x 540 quadrants, one after another, in colour.
- **QUAD12X**, 1440 Hz: the red, green and blue channels of each quadrant, one
  after another, each shown grey.

PsychMetal's ProPixx mode does the packing and keeps the books. You draw each
sub-frame as if it were a whole 960 x 540 window and flip it. Every 4th or 12th
flip packs the sub-frames into one frame and flips that. Each sub-frame's onset
is reported. PsychMetal does not talk to the projector's video path. It only
draws the frame the projector expects, and optionally switches the projector's
sequencer through VPixx's own software.

```matlab
w = PsychMetal('OpenWindow', 1, 0);                 % the projector's screen
[subRect, subIfi] = PsychMetal('ProPixx', w, 12);   % 960x540 sub-frames, 1/1440 s each
for k = 1:12 * 120                                  % one second
    x = 480 + 300 * sin(k / 200);                   % a dot moving at 1440 Hz
    PsychMetal('FillOval', w, 255, [x - 20, 250, x + 20, 290]);
    PsychMetal('Flip', w);                          % ends sub-frame k; every 12th one is flipped
end
times = PsychMetal('ProPixxTimes', w);              % [frame subFrame onset status vbl token]
PsychMetal('ProPixx', w, 0);
PsychMetal('Close', w);
```

```python
w, rect, ifi = pm.open_window(1, 0)
sub_rect, sub_ifi = pm.propixx(w, 12)
for k in range(12 * 120):
    x = 480 + 300 * math.sin(k / 200)
    pm.fill_oval(w, 255, [x - 20, 250, x + 20, 290])
    pm.flip(w)
times = pm.propixx_times(w)    # frame, sub_frame, onset, status, vbl, token (from 0)
pm.propixx(w, 0)
```

## Order

Sub-frame k (from 0) goes to quadrant k mod 4: top left, top right, bottom left, bottom
right. In QUAD12X it also goes into a colour channel: red for sub-frames 1-4
(MATLAB) or 0-3 (Python), green for the next four, blue for the last four. This
is the order VPixx documents for QUAD12X (Q1R, Q2R, Q3R, Q4R, Q1G, ... Q4B) and
the one PTB's PsychProPixx uses. PsychMetal's tests check that the packed frame
holds each sub-frame in that place, pixel for pixel. **Nothing in PsychMetal
can check that the projector shows them in that order.** That is a measurement:
`probes/propixx_order_v1.py`, below.

In QUAD12X each sub-frame is shown from one channel only, so draw in grey. A
coloured draw contributes only its red, green or blue part, whichever channel
that sub-frame is in.

## Timing

`Flip` returns `[vbl onset returned missed slipped]` for the sub-frame:

- **vbl**: the refresh at which the Mac sends the packed frame.
- **onset**: when the projector shows this sub-frame, which is vbl + delay
  refreshes + (k − 1) sub-frame periods.

Only the Flip that completes a frame waits. The others return at once with
predicted times. `missed` and `slipped` describe the 120 Hz frame, and the
completing Flip reports them. `Flip(w, when)` asks for the sub-frame's onset at
or after `when`. The frame's refresh is chosen to satisfy the latest such
request among its sub-frames.

`ProPixxTimes` gives one row for every sub-frame flipped. Once the display has
reported the frame shown (status 0), vbl is the time it reported. Until then,
vbl is the projected time (status 2). Reports come about a refresh after a
frame, so read the table after the trial. Two failures matter more here than at
120 Hz:

- **A dropped frame (status 1)**: none of its sub-frames was shown.
- **A late frame**: its vbl is more than one refresh after the frame before it.
  The frame before stayed on the screen for an extra refresh, so **all 4 or 12
  of its sub-frames were shown again**. At 1440 Hz that is 12 repeated
  sub-frames, an 8.3 ms freeze.

Count both after every run. The demo and the probe do.

**delay** is the projector's latency, in refreshes, from the refresh a frame is
sent at to the start of its first sub-frame. It defaults to 2, an assumption, not a
measurement: PsychMetal cannot see the projector, and the onsets are only as
right as this number.
Measure it with a photodiode (the probe's `flash` pattern) and pass your value:
`PsychMetal('ProPixx', w, 12, delay)`, or `pm.propixx(w, 12, delay)`.

## The projector

Before a session, check the projector:

```matlab
status = PsychMetal('ProPixxStatus')   % no window needed
PsychMetal('ProPixxWake')              % out of its sleep mode
PsychMetal('ProPixxSleep')
```

```python
pm.propixx_status()
pm.propixx_wake()
pm.propixx_sleep()
```

`ProPixxStatus` returns these fields:

- **library**: VPixx's library was found and loaded.
- **path**: where it was loaded from.
- **ready**: a VPixx device answered over USB.
- **propixx**: it is a PROPixx projector.
- **controller**: it is a PROPixx controller.
- **awake**: the projector is not in its sleep mode.
- **program**: the sequencer's current program, for example `RGB` or `QUAD12X`.
- **message**: what went wrong, or empty.

`ProPixxStatus` opens the connection, reads, and closes it. It changes nothing.
`ProPixxWake` and `ProPixxSleep` return the status afterwards. They are refused
when the software or the projector cannot be reached, or when the projector
does not change state. Software cannot switch the projector's power on; it can
only wake it from sleep.

`sequencer`, the last argument of `ProPixx`, decides what PsychMetal does with
the projector when the mode is turned on:

- **'auto'** (the default) does all of the following, and warns
  (`PsychMetal:ProPixxSequencer`) and carries on if any step fails:
  - checks that a VPixx device answers and that it is a PROPixx or its
    controller
  - wakes the projector if it is asleep, and says so
  - reads the program it is in
  - sets QUAD4X or QUAD12X
  - reads the program back, to confirm the mode took
  - closes the connection

  At `ProPixx(w, 0)` or Close it puts the program back as it was. It does not
  put the projector back to sleep.
- **true** does the same, but refuses instead of warning. The mode is not
  turned on, and the window stays whole.
- **false** leaves the projector alone.

### VPixx's library

PsychMetal talks to the projector through **libdpx**, VPixx's own C library.
VPixx publishes no source for it. It is a compiled library (`libdpx.dylib`)
that comes with VPixx Software Tools and inside pypixxlib, and VPixx's MATLAB
MEX and Python package are both built on it.

PsychMetal does not ship libdpx and does not link against it. The engine
(`PsychMetalVPixx.h`) loads it at run time, the first time a projector command
needs it, from the first of these places that has it:

1. **`PSYCHMETAL_LIBDPX`**: an environment variable holding the full path of
   `libdpx.dylib`.
2. **Inside an installed pypixxlib** (Python only):
   `pypixxlib/lib/mac/libdpx.dylib`. PsychMetal finds pypixxlib without
   importing it. It loads the same file pypixxlib does, so the two share one
   copy.
3. **`vpixx/libdpx.dylib` beside the package folder**: in the repository, the
   `vpixx` folder at its root; with the release ZIP, make a `vpixx` folder next
   to the unzipped PsychMetal-0.12.0 folder and copy `libdpx.dylib` into it.

Once loaded, libdpx stays loaded. This is one implementation for MATLAB,
Octave and Python. It is also the only way Octave can reach the projector,
because VPixx ships no Datapixx MEX for Octave on macOS, as far as we know.

The calls are `DPxOpen`, `DPxIsReady`, `DPxIsPropixx`, `DPxIsPropixxCtrl`,
`DPxIsPPxAwake`, `DPxSetPPxAwake`, `DPxSetPPxSleep`, `DPxGetPPxDlpSeqPgrm`,
`DPxSetPPxDlpSeqPgrm`, `DPxUpdateRegCache` and `DPxClose`. Their C declarations
come from pypixxlib's wrapper, not VPixx's header, which has not been seen yet.
The sequencer programs are register values (QUAD4X `0x20`, QUAD12X `0x50`).

**When libdpx is not found, MATLAB falls back to VPixx's Datapixx MEX** if it is
on the path. The MEX has the same subcommands under other names: `Open` (its
`isReady`), `IsPropixx`, `IsPropixxCtrl`, `IsPropixxAwake`, `SetPropixxAwake`,
`SetPropixxSleep`, `SetPropixxDlpSequenceProgram` (2 or 5), `RegWrRd` and
`Close`. PTB's documentation lists no getter for the sequencer program.
PsychMetal calls `GetPropixxDlpSequenceProgram` where the MEX has it. Where it
does not:

- `program` is empty.
- The mode is not confirmed after it is set.
- The program put back afterwards is RGB, not necessarily the one before.

With neither libdpx nor the MEX, `ProPixxStatus` reports the library missing.
Set the mode in VPixx's software, or pass false.

**Not yet known:**

- **Two copies of libdpx in one MATLAB session.** If libdpx is loaded by
  PsychMetal and the Datapixx MEX is also used in the same session (for
  triggers, say), there are two copies of the library. Each opens the device
  separately. Whether that works is untested. PsychMetal holds the connection
  only for the moment of each command.
- **Where VPixx Software Tools installs `libdpx.dylib`.** This is to be filled
  in once it is installed on a Mac. Until then, use `PSYCHMETAL_LIBDPX` or
  pypixxlib.

Everything else in VPixx's software (digital I/O, triggers, the ADC, audio) is
not wrapped. Call `Datapixx(...)` or pypixxlib in the same script; nothing in
PsychMetal conflicts with them. The exception would be register writes that
must happen at a particular flip (PTB's psync'd updates), which PsychMetal does
not yet do.

The tests check all of this against stand-ins that hold a projector in memory,
in `tests/fake_vpixx`:

- a fake libdpx in C, which the tests build and the engine loads with
  `dlopen`, exactly as it would load the real one
- a fake Datapixx MEX **None of it has been
run against a real PROPixx.** The function names come from VPixx's and PTB's
documentation, and a misnamed call would show up as a message in
`ProPixxStatus`.

## Inside the mode

- Drawing commands given `w` draw into the current sub-frame. `Rect`,
  `WindowSize` and the default size of `OpenOffscreenWindow` are a sub-frame's.
- Each sub-frame starts as the background colour. `BackgroundColor` takes
  effect from the next sub-frame.
- The transform carries over from one sub-frame to the next, as it does across
  flips. PushMatrix and PopMatrix must pair within a sub-frame.
- Clip and blend mode are the program's own, and packing does not change them.
- Your own offscreen windows and textures can be drawn into sub-frames.
- `GetImage` (with readback) returns the packed frame.
- QueueFlip, PlayTimeline and PlayMovie are refused. Draw movie frames with
  DrawMovieFrame and Flip each sub-frame instead.
- Sub-frames drawn when the mode is turned off are not shown.
- The window must have an even width and height. One that is not 1920 x 1080
  gets a warning. On another display the four quadrants are simply what you
  see.

## Cost

Every sub-frame costs a few commands and a Flip, and 12 of them must fit in
8.3 ms. In Python on the scripted engine this is easily met. In Octave 8.4 in
a slow Linux container it was not: about 1 ms per sub-frame, so most frames
were late. Octave 11 and MATLAB on an Apple silicon Mac are faster, but how
much faster is not yet measured. Run the propeller demo and read its late-frame
count. Batch draws (one FillRect call with 4xN rects), and draw what does not
change into an offscreen window once, as the demo does.

## The demo

- **MATLAB/Octave**: `PsychMetalPropellerDemo(seconds, options)`
- **Python**: `python/propeller_demo.py`

Six propellers turn at the same speed. Each is redrawn at a different rate:
1440, 720, 480, 240, 120 and 60 Hz in QUAD12X (480, 240, 120 and 60 Hz in
QUAD4X). Fixate the central dot. The slow ones show a few separate blades at
once, and the fast ones a continuous sweep. At the default 5 turns per second,
a blade's tip moves about 2 pixels per sub-frame at 1440 Hz, which is less than
the blade is wide, and 4 pixels at 720 Hz, just more. Whether 1440 and 720 Hz
look different is the question the demo asks. The demo reports frames, dropped
sub-frames, late frames and every onset.

## Measuring order and delay

Run `probes/propixx_order_v1.py [staircase|dots|flash] [4|12] [seconds]` from
the folder above the release. It writes every sub-frame's onset to a CSV.

- **staircase**: sub-frame k is a uniform field at level (k + 1) / rate. A
  photodiode on an oscilloscope, or on the controller's analog input, shows a
  sawtooth of 4 or 12 rising steps per 1/120 s. A phone camera at a short
  exposure shows bands, because its rolling shutter reads rows at different
  times.
- **dots**: one dot per sub-frame, stepping down the screen. Saccade across it,
  and the order shows as a staircase of dots. This is crude.
- **flash**: sub-frame 1 of every 60th frame is white. Its measured onset minus
  the onset in the CSV is the error in `delay`.
