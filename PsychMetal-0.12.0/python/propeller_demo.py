#!/usr/bin/env python3
"""Propellers turning at the same speed, each redrawn at a different rate, on a
VPixx PROPixx in a fast mode: 1440, 720, 480, 240, 120 and 60 Hz side by side.

    python3 propeller_demo.py                     # QUAD12X, 20 s; Escape or a click ends it
    python3 propeller_demo.py --mode 4            # QUAD4X: 480, 240, 120 and 60 Hz, in colour
    python3 propeller_demo.py --speed 5 --blades 3
    python3 propeller_demo.py --screen 1 --delay 2 --sequencer off

MATLAB and Octave: PsychMetalPropellerDemo(seconds, options), with options a
struct of the same names.

Every propeller turns speed revolutions per second, clockwise. The fastest is
redrawn every sub-frame; each of the others holds its position for a whole
number of sub-frames, so it is redrawn at the rate on its label. Fixate the dot
in the middle. Where the redraw rate is high the blades smear into a continuous
blur; where it is low you see a few separate blades at once, each held still for
as long as the rate allows: the eye adds up what each sub-frame shows, and the
slower propellers show it as a few positions instead of a sweep. At the default
5 turns per second the tip of a blade moves 2 pixels a sub-frame, less than the
blade is wide, so 1440 Hz is a continuous sweep on the screen; at 720 Hz each
step is 4 pixels, just more than the width, and at 480 Hz 6. Whether you can
see 1440 and 720 Hz apart is the question the demo asks.

The angle of every propeller is set from the number of the sub-frame, counted
from the start, so a dropped frame does not shift what comes after it. The
window must be the projector's, 1920 x 1080 at 120 Hz; propixx() puts the
projector in the mode through VPixx's pypixxlib when it is installed
(--sequencer auto), and otherwise it must be set in VPixx's software. On any
other display you see the four quadrants of the packed frame.

The report includes every sub-frame's onset from propixx_times: the time of
the frame's refresh, as the display reported it, plus the projector's delay
(--delay, in refreshes; 2 unless given, and not measured here) and the
sub-frame's place in the frame.

SPDX-License-Identifier: MIT
"""
import argparse
import math

import numpy as np

import psychmetal as pm


def propeller_demo(seconds=20, mode=12, speed=5.0, blades=2, screen=None, delay=2, sequencer='auto'):
    if not (seconds > 0):
        raise ValueError('seconds must be positive.')
    if mode not in (4, 12):
        raise ValueError('mode must be 4 (QUAD4X, 480 Hz) or 12 (QUAD12X, 1440 Hz).')
    if not (math.isfinite(speed) and speed != 0):
        raise ValueError('speed must be finite revolutions per second, not 0; negative turns counterclockwise.')
    if not (blades == int(blades) and 1 <= blades <= 8):
        raise ValueError('blades must be a whole number from 1 to 8.')
    w, _, ifi = pm.open_window(screen, 0)
    try:
        sub_rect, sub_ifi = pm.propixx(w, mode, delay, sequencer)
        rate = round(1 / sub_ifi)                                # sub-frames per second, 1440 at 120 Hz
        holds = (1, 2, 3, 6, 12, 24) if mode == 12 else (1, 2, 4, 8)
        rates = [rate / h for h in holds]
        width, height = sub_rect[2], sub_rect[3]
        columns, rows = 3, 2
        cell_w, cell_h = width / columns, height / rows
        radius = 0.36 * min(cell_w, cell_h)
        bar = max(3.0, 0.04 * radius)                       # thin: at 720 Hz a tip moves more than its width
        centres = [((i % columns + 0.5) * cell_w, (i // columns + 0.45) * cell_h) for i in range(len(holds))]
        # The labels, the hubs and the fixation dot do not change: drawn once, into a
        # texture, so a sub-frame takes three calls: the blades, the texture, flip.
        labels, _ = pm.open_offscreen_window(w, [0, 0, 0, 0], sub_rect)
        size = round(0.075 * cell_h)
        for (cx, cy), r in zip(centres, rates):
            text = f'{r:g} Hz'
            tw = pm.text_bounds(w, text, size)[0][2]
            pm.draw_text(labels, text, cx - tw / 2, cy + radius + 0.06 * cell_h, 170, size)
        dot = max(2.0, 0.006 * width)
        pm.fill_oval(labels, [255, 0, 0], [width / 2 - dot, height / 2 - dot, width / 2 + dot, height / 2 + dot])
        pm.fill_oval(labels, 255, [[cx - bar for cx, _ in centres], [cy - bar for _, cy in centres],
                                   [cx + bar for cx, _ in centres], [cy + bar for _, cy in centres]])
        print(f'PROPixx {"QUAD12X" if mode == 12 else "QUAD4X"}: {rate} sub-frames per second. '
              f'{blades} blade{"s" if blades > 1 else ""}, {abs(speed):g} turns per second '
              f'{"clockwise" if speed > 0 else "counterclockwise"}; redrawn at '
              + ', '.join(f'{r:g}' for r in rates) + ' Hz.')
        pm.hide_cursor()
        escape = pm.kb_name('ESCAPE')
        began = pm.get_secs()
        sub_frame = 0
        while pm.get_secs() - began < seconds:
            if sub_frame % mode == 0:                            # check input once a frame, not every sub-frame
                _, _, buttons = pm.get_mouse(w)
                if pm.kb_check()[2][escape] or any(buttons):
                    break
            rects, angles = [], []
            for (cx, cy), hold in zip(centres, holds):
                shown = (sub_frame // hold) * hold / rate        # the time of the sub-frame this one repeats
                turn = 360.0 * speed * shown
                for b in range(blades):                          # a blade from the hub outward
                    a = math.radians(turn + 360.0 * b / blades)
                    mx, my = cx + radius / 2 * math.cos(a), cy + radius / 2 * math.sin(a)
                    rects.append([mx - radius / 2, my - bar / 2, mx + radius / 2, my + bar / 2])
                    angles.append(turn + 360.0 * b / blades)
            pm.fill_rect(w, 255, list(map(list, zip(*rects))), angle=angles)
            pm.draw_texture(w, labels)
            pm.flip(w)
            sub_frame += 1
        times = pm.propixx_times(w)
        pm.propixx(w, 0)
    finally:
        pm.show_cursor()
        pm.close(w)
    frames = len(times) // mode
    dropped = int((times[:, 3] == 1).sum()) if len(times) else 0
    # A frame sent a refresh or more late leaves the one before it on the screen:
    # all of its sub-frames are shown again.
    vbl = times[::mode, 4]
    late = int((np.diff(vbl) > 1.5 * mode * sub_ifi).sum())
    print(f'{frames} frames of {mode} sub-frames ({len(times)} sub-frames); {dropped} sub-frames in frames '
          f'reported dropped; {late} frames late, each repeating the {mode} sub-frames before it.')
    return dict(frames=frames, sub_frames=len(times), dropped=dropped, late=late, rates=rates, times=times)



def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('seconds', nargs='?', type=float, default=20)
    parser.add_argument('--mode', type=int, choices=(4, 12), default=12, help='4: QUAD4X, 480 Hz; 12: QUAD12X, 1440 Hz')
    parser.add_argument('--speed', type=float, default=5.0, help='turns per second, clockwise; negative: counterclockwise')
    parser.add_argument('--blades', type=int, default=2, help='blades on each propeller, 1 to 8')
    parser.add_argument('--screen', type=int, default=None, help='the projector\'s screen number (default: the last display)')
    parser.add_argument('--delay', type=float, default=2, help='the projector\'s latency in refreshes, for the onsets reported')
    parser.add_argument('--sequencer', choices=('auto', 'on', 'off'), default='auto',
                        help='set the projector\'s mode through pypixxlib: auto (if installed), on (required), off')
    parser.add_argument('--threaded', action='store_true', help='run as MATLAB does, on a worker thread')
    args = parser.parse_args()
    sequencer = {'auto': 'auto', 'on': True, 'off': False}[args.sequencer]
    pm.run(propeller_demo, args.seconds, args.mode, args.speed, args.blades, args.screen, args.delay, sequencer,
           threaded=args.threaded)


if __name__ == '__main__':
    main()
