"""Explicit preflight using existing metadata and confirmed presentation history.

No frames are submitted, no modes are changed and no calibration is guessed.
Call before/after a trial: collecting diagnostics may drain GPU work.
"""
import math
from copy import deepcopy
import numpy as np
from . import calibration

__all__ = ['assess', 'collect', 'save', 'to_html']


def assess(environment, diagnostic=None, *, ifi=None, profile=None, keyboard=None, audio=None,
           min_samples=60, discard=0):
    """Pure report builder: pass/warn/fail/unknown checks, never physical certification."""
    if not isinstance(environment, dict):
        raise ValueError('environment must be a dictionary.')
    for v, name, low in ((min_samples, 'min_samples', 2), (discard, 'discard', 0)):
        if isinstance(v, bool) or not isinstance(v, int) or v < low:
            raise ValueError(name + ' must be a whole number in range.')
    if ifi is not None and (isinstance(ifi, bool) or not isinstance(ifi, (int, float)) or
                            not math.isfinite(ifi) or ifi <= 0):
        raise ValueError('ifi must be a positive finite number.')
    if diagnostic is not None and not isinstance(diagnostic, dict):
        raise ValueError('diagnostic must be a dictionary.')
    if keyboard is not None and not isinstance(keyboard, dict):
        raise ValueError('keyboard must be a status dictionary.')
    if audio is not None:
        if not isinstance(audio, dict):
            raise ValueError('audio must be a status dictionary.')
        info = audio.get('info', {})
        if not isinstance(info, dict) and (info is not None or audio.get('open')):
            raise ValueError('Open audio requires an info dictionary; closed audio may use None.')
    startup_data = (diagnostic or {}).get('startup', {})
    if not isinstance(startup_data, dict):
        raise ValueError('Diagnostic startup must be a dictionary.')
    checks = []
    def add(name, status, detail):
        checks.append(dict(name=name, status=status, detail=detail))
    gpu = environment.get('gpuAvailable')
    add('metalDevice', 'pass' if gpu is True else 'fail' if gpu is False else 'unknown',
        environment.get('gpuName', 'GPU identity not supplied'))
    debug = environment.get('debuggerAttached')
    add('debugger', 'warn' if debug is True else 'pass' if debug is False else 'unknown',
        'Debugger instrumentation can disturb timing.' if debug else 'Debugger state reported by the engine.')
    summary = (diagnostic or {}).get('summary', {})
    if not isinstance(summary, dict):
        raise ValueError('Diagnostic summary must be a dictionary.')
    startup = np.asarray(startup_data.get('status', []), dtype=float).ravel()
    add('startup', 'pass' if len(startup) >= 2 and np.all(startup[-2:] == 0) else
        'fail' if len(startup) else 'unknown',
        'Requires two consecutive confirmed background presentations.')
    width, height = summary.get('renderWidth'), summary.get('renderHeight')
    dimensions = all(not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and v > 0 and v == int(v)
                     for v in (width, height))
    add('renderSurface', 'pass' if dimensions else 'unknown',
        f'{width} x {height} render pixels; this does not measure physical screen size.')
    rb = summary.get('readbackEnabled')
    add('readback', 'warn' if rb else 'pass' if rb is False else 'unknown',
        'Readback copies perturb timing.' if rb else 'No implicit readback is enabled.')
    times = np.asarray((diagnostic or {}).get('actualTimestamp', []), dtype=float).ravel()[discard:]
    status = np.asarray((diagnostic or {}).get('actualStatus', []), dtype=float).ravel()[discard:]
    if len(times) != len(status):
        raise ValueError('Diagnostic timestamp/status lengths differ.')
    good = (status == 0) & np.isfinite(times) & (times > 0)
    pairs = good[:-1] & good[1:]
    intervals = np.diff(times)[pairs]
    long = int(np.sum(intervals > 1.5*ifi)) if ifi is not None else None
    short = int(np.sum(intervals < .5*ifi)) if ifi is not None else None
    errors = int(np.sum(np.isin(status, [1, 3, 4])))
    enough = good.sum() >= min_samples and len(intervals) >= min_samples-1
    cadence = 'fail' if errors or (long is not None and (long or short)) else \
              'unknown' if ifi is None or not enough or not good.all() else 'pass'
    add('cadence', cadence, 'Only adjacent confirmed frames count; this tests the recorded workload, not future trials.')
    profile_data = None
    if profile is not None:
        profile_data = calibration.validate(profile)
        add('profileDimensions', 'pass' if dimensions and profile_data['pixelSize'] == [width, height]
            else 'fail' if dimensions else 'unknown', 'Profile must match actual render pixels.')
        spec = profile_data['gamma'] or profile_data['lut']
        active = summary.get('calibrationTransferMatches')
        if spec and summary.get('bitDepth') == 16:
            active = False
        add('profileTransfer', 'pass' if spec and active is True else 'fail' if spec and active is False
            else 'unknown', 'Profile data must be applied explicitly; supplied measurements are not physically verified.')
    else:
        add('calibrationProfile', 'unknown', 'No measured geometry/SDR profile was supplied.')
    if keyboard is None or not keyboard.get('created') or not keyboard.get('running'):
        add('keyboardTimestamps', 'unknown', 'No running response queue was assessed.')
    elif keyboard.get('dropped', 0):
        add('keyboardTimestamps', 'fail', 'Response queue reported lost events.')
    else:
        add('keyboardTimestamps', 'pass' if keyboard.get('eventTimestamps') else 'warn',
            'System event timestamps.' if keyboard.get('eventTimestamps') else 'Fallback polling; timestamps include scan delay.')
    if audio is not None:
        if not isinstance(audio, dict):
            raise ValueError('audio must be a status dictionary.')
        if audio.get('open'):
            info = audio.get('info', {})
            state = 'pass' if info.get('timed') else 'warn'
            if audio.get('lostEvents', 0) or audio.get('clippedSamples', 0):
                state = 'fail'
            add('audioTimingModel', state, 'Device-reported latency/route model; not measured speaker or audiovisual onset.')
    statuses = {c['status'] for c in checks}
    result = 'fail' if 'fail' in statuses else 'needs-review' if statuses & {'warn', 'unknown'} else 'pass'
    return dict(schemaVersion=1, softwareReadiness=result, checks=checks, environment=deepcopy(environment),
                window=deepcopy(summary), keyboard=deepcopy(keyboard), audio=deepcopy(audio), profile=profile_data,
                timing=dict(expectedIFI=ifi, frames=len(times), confirmed=int(good.sum()),
                            unconfirmed=int((~good).sum()), errorStatuses=errors, longIntervals=long,
                            shortIntervals=short, adjacentIntervals=len(intervals),
                            measuredHz=float(1/intervals.mean()) if len(intervals) and intervals.mean() > 0 else None),
                physicalTimingVerified=False, physicalCalibrationVerified=False)


def collect(w=None, *, profile=None, min_samples=60, discard=0, strict=False):
    """Collect metadata once; strict requires every software check to pass.

    This does not open/start a keyboard queue, enable readback or submit frames.
    A profile is checked against the currently applied SDR transfer function.
    """
    import psychmetal as pm
    if not isinstance(strict, bool):
        raise ValueError('strict must be bool.')
    environment = pm.environment_report()
    diagnostic = None
    ifi = None
    if w is not None:
        pm._open(w, 'readiness.collect')
        diagnostic = pm.diagnostic(w)
        ifi = float(pm._S['ifi'])
        if profile is not None:
            p = calibration.validate(profile)
            spec = p['gamma'] or p['lut']
            active = pm.linearize(w)
            diagnostic['summary']['calibrationTransferMatches'] = bool(
                spec and active is not None and np.array_equal(np.asarray(spec).reshape(-1), np.asarray(active).reshape(-1)))
    keyboard = pm.kb_queue_status()
    report = assess(environment, diagnostic, ifi=ifi, profile=profile, keyboard=keyboard, audio=pm.audio_status(),
                    min_samples=min_samples, discard=discard)
    if strict and report['softwareReadiness'] != 'pass':
        raise RuntimeError('Preflight requires review: ' + ', '.join(
            c['name'] + '=' + c['status'] for c in report['checks'] if c['status'] != 'pass'))
    return report


def save(report, path):
    """Export an explicit report as new strict JSON, with unknowns encoded as null."""
    from .environment import export
    return export(report, path)


def to_html(report):
    """Static, escaped report for the phone's existing diagnostic report viewer."""
    from html import escape
    rows = ''.join('<tr><td>'+escape(str(c['status']))+'</td><td>'+escape(str(c['name']))+
                   '</td><td>'+escape(str(c['detail']))+'</td></tr>' for c in report['checks'])
    timing = report['timing']
    rate = timing['measuredHz']
    rate_text = 'not measured' if rate is None else f'{rate:.3f} Hz'
    return ('<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<style>body{font:16px -apple-system,sans-serif;padding:16px;color:#172231}'
            'table{border-collapse:collapse;width:100%}td{border-bottom:1px solid #ddd;padding:8px;vertical-align:top}'
            '</style></head><body><h1>Setup readiness</h1><p>'+escape(report['softwareReadiness'])+
            '</p><p>'+str(timing['confirmed'])+' confirmed frames; '+escape(rate_text)+
            '. Unknown fields require review.</p><table>'+rows+'</table><p>System-reported and observed software behavior only. '
            'Physical light/sound onset and calibration have not been measured.</p></body></html>')
