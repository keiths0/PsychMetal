#!/usr/bin/env python3
"""Explicit blank-frame readiness check; run before an experiment, never in a trial."""
import argparse
import math
import psychmetal as pm


def readiness_demo(seconds=5, profile=None, output=None):
    if not math.isfinite(seconds) or not 2 <= seconds <= 120:
        raise ValueError('seconds must be 2..120.')
    p = pm.calibration.load(profile) if profile else None
    with pm.open_window() as (w, rect, ifi):
        if p:
            pm.calibration.apply(w, p)
        warmup = max(60, round(1/ifi))
        measured = max(60, round(seconds/ifi))
        for frame in range(warmup+measured):
            if pm.kb_check()[2][pm.kb_name('ESCAPE')]:
                break
            pm.fill_rect(w, 0)
            pm.flip(w)
        report = pm.readiness.collect(w, profile=p, discard=warmup)
    for check in report['checks']:
        print(f"{check['status']:>7}  {check['name']}: {check['detail']}")
    print('Software readiness:', report['softwareReadiness'])
    print('Physical onset and photometric accuracy are not certified.')
    if output:
        pm.readiness.save(report, output)
    report['report_html'] = pm.readiness.to_html(report)
    return report


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds',type=float,default=5)
    parser.add_argument('--profile')
    parser.add_argument('--output')
    args=parser.parse_args()
    pm.run(readiness_demo,args.seconds,args.profile,args.output)
