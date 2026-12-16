#!/usr/bin/env python3
"""Probe: the order and timing of a PROPixx's sub-frames in QUAD4X and QUAD12X.

    python3 probes/propixx_order_v1.py                      # QUAD12X staircase, 10 s
    python3 probes/propixx_order_v1.py staircase 4 30       # QUAD4X, 30 s
    python3 probes/propixx_order_v1.py dots 12
    python3 probes/propixx_order_v1.py flash 12 20

PsychMetal packs sub-frame k (from 0) into quadrant k mod 4 (top left, top right,
bottom left, bottom right) and, in QUAD12X, the red channel for k 0-3, green for
4-7 and blue for 8-11: the order VPixx documents and PTB's PsychProPixx uses.
Neither PsychMetal nor this probe can see the projector, so the order and the
projector's delay are measured outside it:

  staircase  sub-frame k is a uniform field at level (k + 1) / rate: each frame
             is a ramp, darkest first, brightest last, then the next frame
             starts dark again. A photodiode on an oscilloscope, or on the
             PROPixx controller's analog input, shows a sawtooth of rate steps
             per 1/120 s; a step out of place is a sub-frame out of order. A
             phone camera at a short exposure shows it too: its rolling shutter
             reads rows at different times, so the field comes out as bands,
             brightest to darkest down the picture, repeating.
  dots       sub-frame k is one small dot, at height k across the screen. Look
             at the top, then saccade across: the sub-frames land on different
             parts of the retina and the dots appear as a staircase if the order
             is right, a jumble if not. Crude, but needs nothing.
  flash      every 60th frame, sub-frame 0 is white and everything else black:
             one flash of 1/rate of a refresh per half second at 120 Hz. With a
             photodiode, its onset minus the onset written in the CSV (vbl +
             delay + 0) is the error in the delay; the CSV's delay is the 2
             refreshes propixx() assumes unless told otherwise (--delay).

Every sub-frame's onset is written to propixx_order_v1_<pattern>_<rate>x.csv in
the current folder: frame, sub_frame, onset, status, vbl, token, as
propixx_times returns them. Frames reported dropped or sent late are counted.
Uses the 0.12.0 package by default (PM_VERSION). Escape or a click ends it.

SPDX-License-Identifier: MIT
"""
import argparse
import os
import sys

import numpy as np

VERSION = os.environ.get('PM_VERSION', '0.12.0')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'PsychMetal-' + VERSION, 'python'))
import psychmetal as pm  # noqa: E402


def run(pattern, rate, seconds, screen, delay, sequencer):
    w, _, ifi = pm.open_window(screen, 0)
    try:
        sub_rect, sub_ifi = pm.propixx(w, rate, delay, sequencer)
        width, height = sub_rect[2], sub_rect[3]
        dot = max(3.0, round(0.01 * height))
        pm.hide_cursor()
        escape = pm.kb_name('ESCAPE')
        began = pm.get_secs()
        frame = 0
        while pm.get_secs() - began < seconds:
            _, _, buttons = pm.get_mouse(w)
            if pm.kb_check()[2][escape] or any(buttons):
                break
            for k in range(rate):
                if pattern == 'staircase':
                    pm.fill_rect(w, 255 * (k + 1) / rate)
                elif pattern == 'dots':
                    y = (k + 0.5) * height / rate
                    pm.fill_oval(w, 255, [width / 2 - dot, y - dot, width / 2 + dot, y + dot])
                elif k == 0 and frame % 60 == 0:
                    pm.fill_rect(w, 255)
                pm.flip(w)
            frame += 1
        times = pm.propixx_times(w)
        pm.propixx(w, 0)
    finally:
        pm.show_cursor()
        pm.close(w)
    name = f'propixx_order_v1_{pattern}_{rate}x.csv'
    np.savetxt(name, times, delimiter=',', fmt=['%d', '%d', '%.6f', '%d', '%.6f', '%d'],
               header='frame,sub_frame,onset,status,vbl,token', comments='')
    vbl = times[::rate, 4]
    late = int((np.diff(vbl) > 1.5 * rate * sub_ifi).sum())
    dropped = int((times[::rate, 3] == 1).sum())
    pending = int((times[::rate, 3] == 2).sum())
    print(f'{len(vbl)} frames of {rate} sub-frames: {dropped} reported dropped, {late} sent late (the frame '
          f'before repeated), {pending} with no report. Onsets assume a delay of {delay:g} refreshes. '
          f'Written to {name}.')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('pattern', nargs='?', choices=('staircase', 'dots', 'flash'), default='staircase')
    parser.add_argument('rate', nargs='?', type=int, choices=(4, 12), default=12)
    parser.add_argument('seconds', nargs='?', type=float, default=10)
    parser.add_argument('--screen', type=int, default=None, help="the projector's screen number (default: the last)")
    parser.add_argument('--delay', type=float, default=2, help="the projector's latency in refreshes, for the onsets")
    parser.add_argument('--sequencer', choices=('auto', 'on', 'off'), default='auto')
    args = parser.parse_args()
    pm.run(run, args.pattern, args.rate, args.seconds, args.screen, args.delay,
           {'auto': 'auto', 'on': True, 'off': False}[args.sequencer])


if __name__ == '__main__':
    main()
