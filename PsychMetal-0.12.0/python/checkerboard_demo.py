#!/usr/bin/env python3
"""A circular checkerboard of black and white checks that turns, expands and
reverses contrast: wedges around the centre, rings out from it.

    python3 checkerboard_demo.py                       # 30 s; Escape (three fingers on a phone) or a click ends it
    python3 checkerboard_demo.py --rotation 0 --expansion 0 --flicker 8    # a still board reversing at 8 Hz
    python3 checkerboard_demo.py --rotation -3         # counterclockwise; --expansion -2 contracts
    python3 checkerboard_demo.py --wedges 24 --rings 12 --spacing linear

MATLAB and Octave: PsychMetalCheckerboardDemo(seconds, options), with options a
struct of the same names.

Spatial. wedges around the circle (even, so they alternate all the way round)
and rings from the inner to the outer radius, each one check deep. With
spacing 'log' (the default) every ring is the same factor wider than the one
inside it, as receptive fields and cortical magnification scale with
eccentricity, and by default the inner radius makes the checks square (a ring's
log width equals a wedge's angle). With 'linear' the rings are equally wide and
the inner radius defaults to none. inner sets it as a fraction of the outer.

Motion. rotation is seconds per turn, clockwise (negative: counterclockwise; 0:
still). expansion is seconds for the rings to move out by two rings, one black
and one white (negative contracts; 0: still); rings come in at the centre and
leave at the edge without a seam. With log spacing each ring widens and speeds
up as it moves out, keeping its shape, and with the rotation each check spirals.

Flicker. A square-wave contrast reversal, flicker full cycles per second (0:
none): black checks turn white and white turn black at once. Each polarity is
held for the whole number of refreshes nearest half a cycle, so the rate is one
the display can make (at 60 Hz, 4 Hz is 8 refreshes each way, 3.75 Hz); the rate
shown is printed. Turn, expansion and polarity are set for the time each frame
reaches the screen, counted in refreshes from the start, so a dropped frame
does not shift the frames after it.

The checks are computed per pixel by a custom Metal shader
(checkerboard-demo.metal, beside this file) and turned by draw_shader's angle:
no texture, nothing resampled, every edge antialiased over one pixel.

SPDX-License-Identifier: MIT
"""
import argparse
import math
import sys
from pathlib import Path

import psychmetal as pm
from audio_demo import safe_area

SHADER = Path(__file__).resolve().with_name('checkerboard-demo.metal')


def checkerboard_demo(seconds=30, rotation=3.0, expansion=2.0, flicker=4.0, wedges=16, rings=8,
                      spacing='log', inner=None):
    if not (seconds > 0):
        raise ValueError('seconds must be positive.')
    for name, value in (('rotation', rotation), ('expansion', expansion)):
        if not math.isfinite(value):
            raise ValueError(f'{name} must be finite seconds (0: still).')
    if not (math.isfinite(flicker) and flicker >= 0):
        raise ValueError('flicker must be 0 or more cycles per second.')
    if not (wedges == int(wedges) and wedges >= 2 and wedges % 2 == 0):
        raise ValueError('wedges must be even, 2 or more: they alternate all the way round.')
    if not (rings == int(rings) and rings >= 1):
        raise ValueError('rings must be a whole number, 1 or more.')
    if spacing not in ('log', 'linear'):
        raise ValueError("spacing must be 'log' or 'linear'.")
    if inner is not None and not (0 <= inner < 1) or (spacing == 'log' and inner == 0):
        raise ValueError('inner must be at least 0 and less than 1 (more than 0 for log spacing).')
    source = SHADER.read_text(encoding='utf-8')
    w, rect, ifi = pm.open_window(None, 128)                     # mid-grey, the checks' mean
    try:
        area = safe_area(w, rect)                                # clear of a phone's camera housing
        cx, cy = (area[0] + area[2]) / 2, (area[1] + area[3]) / 2
        R = 0.48 * min(area[2] - area[0], area[3] - area[1])
        logarithmic = spacing == 'log'
        if inner is None:
            r0 = R / math.exp(2 * math.pi * rings / wedges) if logarithmic else 0.0
        else:
            r0 = inner * R
        shader = pm.create_shader(w, source)
        patch = [cx - R, cy - R, cx + R, cy + R]
        dot = max(3.0, 0.012 * R)
        hold = max(1, round(1 / (2 * flicker * ifi))) if flicker else 0    # refreshes per polarity
        flicker_hz = 1 / (2 * hold * ifi) if hold else 0.0
        growth = (f', each ring {math.exp(math.log(R / r0) / rings):.3f} times as wide as the one inside it'
                  if logarithmic else ', equally wide')
        motion = []
        motion.append(f'one turn every {abs(rotation):g} s {"clockwise" if rotation > 0 else "counterclockwise"}'
                      if rotation else 'not turning')
        motion.append(f'rings {"expanding" if expansion > 0 else "contracting"} by two every {abs(expansion):g} s'
                      if expansion else 'rings still')
        motion.append(f'contrast reversing at {flicker_hz:.3f} Hz ({hold} refreshes each way)'
                      if hold else 'no flicker')
        print(f'{wedges} wedges and {rings} rings, {spacing} spacing, from {r0:.0f} to {R:.0f} pixels{growth}; '
              + '; '.join(motion) + '.')
        pm.hide_cursor()
        escape = pm.kb_name('ESCAPE')
        touch = sys.platform == 'ios'
        began = vbl = pm.flip(w)[0]
        frames = 0
        while vbl - began < seconds:
            _, _, buttons = pm.get_mouse(w)
            if pm.kb_check()[2][escape] or (not touch and any(buttons)):
                break
            refresh = round((vbl - began) / ifi) + 1             # the refresh this frame is for, from the start
            shown = refresh * ifi
            turn = 360.0 * ((shown / rotation) % 1.0) if rotation else 0.0
            outward = 2.0 * ((shown / expansion) % 1.0) if expansion else 0.0
            polarity = -1.0 if hold and (refresh // hold) % 2 else 1.0
            pm.draw_shader(w, shader, [r0, R, wedges, rings, polarity, outward, float(logarithmic)], patch,
                           angle=turn)
            pm.fill_oval(w, [255, 0, 0], [cx - dot, cy - dot, cx + dot, cy + dot])    # fixation
            vbl = pm.flip(w)[0]
            frames += 1
        dropped = pm.flip_info(w)['droppedFrames']
    finally:
        pm.show_cursor()
        pm.close(w)
    print(f'{frames} frames at {1 / ifi:.1f} Hz; {dropped} reported dropped.')
    return dict(frames=frames, dropped=dropped, flicker_hz=flicker_hz, inner=r0, outer=R)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('seconds', nargs='?', type=float, default=30)
    parser.add_argument('--rotation', type=float, default=3.0, help='seconds per turn, clockwise; negative: counterclockwise; 0: still')
    parser.add_argument('--expansion', type=float, default=2.0, help='seconds for the rings to move out two rings; negative contracts; 0: still')
    parser.add_argument('--flicker', type=float, default=4.0, help='contrast reversal, full cycles per second; 0: none')
    parser.add_argument('--wedges', type=int, default=16, help='wedges around the circle (even)')
    parser.add_argument('--rings', type=int, default=8, help='rings from the inner to the outer radius')
    parser.add_argument('--spacing', choices=('log', 'linear'), default='log', help='ring spacing in eccentricity')
    parser.add_argument('--inner', type=float, default=None, help='inner radius as a fraction of the outer')
    parser.add_argument('--threaded', action='store_true', help='run as MATLAB does, on a worker thread')
    args = parser.parse_args()
    pm.run(checkerboard_demo, args.seconds, args.rotation, args.expansion, args.flicker, args.wedges, args.rings,
           args.spacing, args.inner, threaded=args.threaded)


if __name__ == '__main__':
    main()
