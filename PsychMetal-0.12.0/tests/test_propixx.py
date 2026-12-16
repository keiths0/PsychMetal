#!/usr/bin/env python3
"""The PROPixx fast modes (pm.propixx) through the real Python front end and the
scripted engine, whose software renderer reads back the packed frame.

What this proves: sub-frame k lands in quadrant k mod 4 and, at 12, in the red,
green or blue channel VPixx documents; each sub-frame starts as the background;
the transform carries from one sub-frame to the next; clip and blend state are
the program's again after packing; flip's times and propixx_times follow from
the frame's reported refresh, the delay and the sub-frame's place; when asks for
a sub-frame's onset; the mode refuses what it cannot do and turns off cleanly.
What it cannot prove: anything about the projector, whose order and latency are
measured with probes/propixx_order_v1.py."""
import contextlib
import io
import os
import warnings

import numpy as np

import psychmetal as pm

passed = 0


def check(cond, what):
    global passed
    if not cond:
        raise AssertionError(what)
    passed += 1


def refused(fn, text, what):
    try:
        fn()
    except pm.PsychMetalError as e:
        check(text in str(e), f'{what}: {e}')
        return
    check(False, f'{what} was accepted')


def opened(display='1920x1080@120', color=(30, 30, 30), readback=True):
    os.environ['PM_MOCK_DISPLAY'] = display
    with contextlib.redirect_stdout(io.StringIO()):
        return pm.open_window(0, list(color), readback=readback)


CORNERS = lambda W, H: [(0, 0), (W // 2, 0), (0, H // 2), (W // 2, H // 2)]

# --- packing ------------------------------------------------------------------
for n in (4, 12):
    w, rect, ifi = opened()
    sub_rect, sub_ifi = pm.propixx(w, n, sequencer=False)
    check(list(sub_rect) == [0, 0, 960, 540] and list(pm.rect(w)) == [0, 0, 960, 540] and
          pm.window_size(w) == (960, 540), f'{n}x: the window is a sub-frame')
    check(abs(sub_ifi * n - ifi) < 1e-12, f'{n}x: the sub-frame period')
    for k in range(n):
        pm.fill_rect(w, 10 + 20 * k, [10, 10, 60, 60])
        pm.flip(w)
    img = pm.get_image(w).astype(int)
    for k in range(n):
        x, y = CORNERS(1920, 1080)[k % 4]
        channel = [0, 1, 2] if n == 4 else [k // 4]
        check(all(img[y + 30, x + 30, c] == 10 + 20 * k for c in channel),
              f'{n}x: sub-frame {k} in quadrant {k % 4}, channel(s) {channel}')
        check(all(img[y + 200, x + 200, c] == 30 for c in channel), f'{n}x: sub-frame {k} starts as the background')
    with contextlib.redirect_stdout(io.StringIO()):
        pm.close(w)

# --- what carries from one sub-frame to the next --------------------------------
w, _, ifi = opened(color=(0, 0, 0))
pm.propixx(w, 4, sequencer=False)
pm.translate(w, 100, 50)                       # in force from sub-frame 0 on
pm.fill_rect(w, 200, [0, 0, 20, 20])
pm.flip(w)
check(pm.transform(w) == (1.0, 0.0, 0.0, 1.0, 100.0, 50.0), 'the transform carries to the next sub-frame')
pm.load_identity(w)
pm.clip(w, [0, 0, 300, 300])
pm.blend_function(w, 'add')
pm.fill_rect(w, 40, [0, 0, 20, 20])
pm.fill_rect(w, 40, [0, 0, 20, 20])            # added: 80
pm.flip(w)
check(pm.clip(w) is not None and pm.blend_function(w) == 'add', 'clip and blend kept across the sub-frame flip')
pm.background_color(w, [90, 90, 90])           # from the next sub-frame
pm.fill_rect(w, 40, [500, 0, 520, 20])         # outside the clip: not drawn
pm.flip(w)
pm.clip(w, None)
pm.blend_function(w, 'alpha')
pm.flip(w)                                     # sub-frame 3: the new background only; the frame is flipped
img = pm.get_image(w).astype(int)
check(img[60, 110, 0] == 200 and img[5, 5, 0] == 0, 'sub-frame 0: drawn through the transform')
check(img[5, 965, 0] == 80, 'sub-frame 1: additive, as the program set it')
check(img[545, 510, 0] == 0 and img[840, 400, 0] == 0, 'sub-frame 2: clipped; its background was the old one')
check(img[545, 965, 0] == 90, 'sub-frame 3: the background set during sub-frame 2')
check(pm.clip(w) is None and pm.blend_function(w) == 'alpha', 'state is the program\'s after packing')
with contextlib.redirect_stdout(io.StringIO()):
    pm.close(w)

# --- times ----------------------------------------------------------------------
w, _, ifi = opened(readback=False)
pm.propixx(w, 12, delay=1.5, sequencer=False)
outs = [pm.flip(w) for _ in range(24)]
times = pm.propixx_times(w)
check(times.shape == (24, 6), 'propixx_times: a row per sub-frame')
check((times[:, 0] == np.repeat([0, 1], 12)).all() and (times[:, 1] == np.tile(np.arange(12), 2)).all(),
      'propixx_times: frame and sub-frame from 0')
check(np.allclose(times[:, 2] - times[:, 4], 1.5 * ifi + times[:, 1] * ifi / 12), 'onset = vbl + delay + k sub-frames')
check(np.allclose(np.diff(times[:, 2]), ifi / 12), 'onsets of consecutive frames step by a sub-frame')
check(abs(outs[11][1] - times[11, 2]) < 1e-9 and outs[11][0] == times[11, 4], 'the flip that completes a frame: its times')
check(all(o[3] == 0 and o[4] == 0 for o in outs[:11]), 'sub-frame flips report no miss or slip')
check(len(set(times[:12, 5])) == 1 and times[0, 5] != times[12, 5], 'one token per frame')
before = pm.get_secs()
target = before + 0.1
for k in range(12):
    out = pm.flip(w, target if k == 5 else None)
times = pm.propixx_times(w)
check(times[24 + 5, 2] >= target - 1e-9 and times[24 + 5, 2] < target + ifi, 'when: sub-frame 5\'s onset at or after it, within a refresh')
pm.propixx(w, 0)
check(list(pm.rect(w)) == [0, 0, 1920, 1080], 'off: the window is whole again')
check(pm.propixx_times(w).shape == (36, 6), 'propixx_times after the mode is off: the last run')
with contextlib.redirect_stdout(io.StringIO()):
    pm.close(w)

# --- refusals and clean-up ---------------------------------------------------------
w, _, _ = opened(readback=False)
refused(lambda: pm.propixx(w, 8), 'rate must be 0', 'rate 8')
refused(lambda: pm.propixx(w, 4, delay=-1), 'delay', 'a negative delay')
refused(lambda: pm.propixx(w, 4, sequencer='yes'), 'sequencer', "sequencer='yes'")
refused(lambda: pm.propixx_times(w), 'needs the ProPixx mode', 'times before the mode')
check(pm.propixx(w, 0) is None, 'off when off: nothing')
pm.propixx(w, 4, sequencer=False)
refused(lambda: pm.propixx(w, 12), 'on already', 'turning it on twice')
refused(lambda: pm.queue_flip(w, pm.get_secs() + 1), 'not available in the ProPixx mode', 'queue_flip')
refused(lambda: pm.play_timeline(w, 2), 'not available in the ProPixx mode', 'play_timeline')
woff, r = pm.open_offscreen_window(w)
check(list(r) == [0, 0, 960, 540], 'an offscreen window defaults to a sub-frame\'s size')
pm.fill_rect(woff, 255)
pm.draw_texture(w, woff)                          # the program's own offscreen window, into a sub-frame
pm.flip(w)
pm.fill_rect(w, 255)
with contextlib.redirect_stdout(io.StringIO()):
    pm.close(w)                                   # mid-frame: closes without packing
check(pm._S is None, 'close in the mode')
os.environ['PM_MOCK_DISPLAY'] = '801x600@120'
with contextlib.redirect_stdout(io.StringIO()):
    w, _, _ = pm.open_window(0, 0)
refused(lambda: pm.propixx(w, 4, sequencer=False), 'even width and height', 'an odd width')
with contextlib.redirect_stdout(io.StringIO()):
    pm.close(w)
w, _, _ = opened('1280x720@120', readback=False)
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter('always')
    pm.propixx(w, 4, sequencer=False)
check(any('1920x1080' in str(c.message) for c in caught), 'a window that is not 1920x1080: warned')
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter('always')
    pm.propixx(w, 0)
    pm.propixx(w, 12)                             # sequencer 'auto' without pypixxlib: warns, and runs
check(any('libdpx was not found' in str(c.message) and 'Set it to QUAD12X' in str(c.message) for c in caught) and
      pm._S['propixx'] is not None, "sequencer 'auto' without libdpx: warned, and on")
check(pm.propixx_status()['library'] is False and 'libdpx was not found' in pm.propixx_status()['message'] and
      pm.propixx_status()['path'] is None, 'propixx_status without libdpx')
refused(pm.propixx_wake, 'libdpx was not found', 'propixx_wake without libdpx')
with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    refused(lambda: (pm.propixx(w, 0), pm.propixx(w, 4, sequencer=True)), 'libdpx was not found',
            'sequencer=True without libdpx')
check(list(pm.rect(w)) == [0, 0, 1280, 720] and pm._S['propixx'] is None, 'a refused sequencer leaves the window whole')
with contextlib.redirect_stdout(io.StringIO()):
    pm.close(w)

# --- the projector, through a stand-in for VPixx's libdpx ------------------------------
# The engine loads the stand-in (tests/fake_vpixx/fake_libdpx.c, built here) with
# dlopen, as it would load libdpx.dylib. Once loaded it stays loaded, so the
# library-missing checks above come first. PM_FAKE_LIBDPX sets the device;
# PM_FAKE_LIBDPX_LOG lists the calls.
import subprocess
import sys
import tempfile
scratch = tempfile.mkdtemp()
fake_so = os.environ.get('PM_TEST_FAKE_LIBDPX')
if not fake_so:
    fake_so = os.path.join(scratch, 'libdpx_fake.so')
    subprocess.run(['cc', '-shared', '-fPIC', '-O1', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    'fake_vpixx', 'fake_libdpx.c'), '-o', fake_so], check=True)
log = os.path.join(scratch, 'calls.txt')
os.environ['PM_FAKE_LIBDPX_LOG'] = log
runs = iter(range(1, 1000))


def device(**fields):
    """A fresh fake device; returns nothing. Clears the call log."""
    fields['run'] = next(runs)
    os.environ['PM_FAKE_LIBDPX'] = ','.join(f'{k}={v}' for k, v in fields.items())
    open(log, 'w').close()


def calls():
    with open(log) as f:
        return f.read().split()


# Found inside an installed pypixxlib, without importing it: the path it loads too.
package = os.path.join(scratch, 'site', 'pypixxlib')
os.makedirs(os.path.join(package, 'lib', 'mac'))
with open(os.path.join(package, '__init__.py'), 'w') as f:
    f.write("raise ImportError('PsychMetal must find pypixxlib, not import it')\n")
import shutil
shutil.copy(fake_so, os.path.join(package, 'lib', 'mac', 'libdpx.dylib'))
sys.path.insert(0, os.path.join(scratch, 'site'))
device()
status = pm.propixx_status()
check(status == dict(library=True, ready=True, propixx=True, controller=False, awake=True, program='RGB', message='',
                     path=os.path.join(package, 'lib', 'mac', 'libdpx.dylib')),
      f'propixx_status through the libdpx inside pypixxlib: {status}')
check(calls()[0] == 'DPxOpen' and calls()[-1] == 'DPxClose', 'propixx_status opens and closes the connection')
check('DPxSetPPxDlpSeqPgrm' not in calls() and 'DPxSetPPxAwake' not in calls(), 'propixx_status changes nothing')
sys.path.pop(0)
device(awake=0)
check(pm.propixx_wake()['awake'] is True and pm.propixx_status()['awake'] is True, 'propixx_wake')
check(pm.propixx_sleep()['awake'] is False and pm.propixx_status()['awake'] is False, 'propixx_sleep')
device(ready=0)
refused(pm.propixx_wake, 'No VPixx device answered', 'propixx_wake with nothing connected')
check(calls()[-1] == 'DPxClose', 'the connection is closed after a failure')
device(propixx=0)
check('neither a PROPixx' in pm.propixx_status()['message'], 'another VPixx device')
device(propixx=0, controller=1)
check(pm.propixx_status()['message'] == '', 'the controller alone answers for the projector')
device(program=0x90)
check(pm.propixx_status()['program'] == 'GREY3X', 'program names from libdpx\'s register values')

w, _, _ = opened(readback=False)
device(awake=0)
out = io.StringIO()
with contextlib.redirect_stdout(out):
    pm.propixx(w, 12)
status = pm.propixx_status()
check(status['program'] == 'QUAD12X' and status['awake'] is True, 'propixx: the projector woken and in QUAD12X')
check('was asleep; woke it' in out.getvalue() and 'set to QUAD12X' in out.getvalue(), 'propixx says what it did')
device(program=0x00)
with contextlib.redirect_stdout(io.StringIO()):
    pm.propixx(w, 0)
    pm.propixx(w, 4)
check(calls().index('DPxGetPPxDlpSeqPgrm') < calls().index('DPxSetPPxDlpSeqPgrm'), 'the program before is read first')
with contextlib.redirect_stdout(io.StringIO()):
    pm.propixx(w, 0)
check(pm.propixx_status()['program'] == 'RGB', 'off: the program it was in is back')
device(program=0x10)
with contextlib.redirect_stdout(io.StringIO()):
    pm.propixx(w, 4)
    pm.close(w)
check(pm.propixx_status()['program'] == 'RB3D', 'close: the program it was in is back')
w, _, _ = opened(readback=False)
device(stubborn=1)
refused(lambda: pm.propixx(w, 12, sequencer=True), 'reports RGB after being set to QUAD12X', 'a mode that does not take')
check(pm._S['propixx'] is None, 'refused: the window is whole')
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter('always')
    pm.propixx(w, 12)
check(pm._S['propixx'] is not None and any('reports RGB' in str(c.message) for c in caught),
      "sequencer 'auto': a mode that does not take is warned of, and the mode is on")
pm.propixx(w, 0)
device(ready=0)
refused(lambda: pm.propixx(w, 4, sequencer=True), 'No VPixx device answered', 'sequencer=True with nothing connected')
device()
pm.propixx(w, 4, sequencer=False)
check(calls() == [], 'sequencer=False: the projector is not touched')
with contextlib.redirect_stdout(io.StringIO()):
    pm.close(w)
del os.environ['PM_FAKE_LIBDPX'], os.environ['PM_FAKE_LIBDPX_LOG']

# --- the demo ------------------------------------------------------------------
import propeller_demo
os.environ['PM_MOCK_DISPLAY'] = '1920x1080@120'
os.environ['PM_MOCK_MOUSE'] = '-1,0,0'
for mode, rates in ((12, [1440, 720, 480, 240, 120, 60]), (4, [480, 240, 120, 60])):
    with contextlib.redirect_stdout(io.StringIO()) as text:
        report = pm.run(propeller_demo.propeller_demo, 0.15, mode, 5.0, 2, None, 2, False)
    check(pm._S is None and report['rates'] == rates and report['frames'] >= 3 and
          report['sub_frames'] == report['frames'] * mode and report['dropped'] == 0,
          f'propeller_demo {mode}x: {report["frames"]} frames, rates {report["rates"]}')
for bad in (dict(mode=8), dict(speed=0), dict(blades=9)):
    try:
        propeller_demo.propeller_demo(0.1, **bad)
        check(False, f'propeller_demo refuses {bad}')
    except ValueError:
        pass
print(f'PASS: ProPixx fast modes ({passed} checks): packing, state, times, when, refusals, the projector '
      '(through a stand-in for libdpx), the demo.')
