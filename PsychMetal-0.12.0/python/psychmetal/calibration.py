"""Portable setup profiles and flat-screen visual-angle geometry (schema 1).

Profiles contain user-supplied measurements, never inferred photometry.
No display or file access occurs until explicitly requested.
"""
import json
from pathlib import Path
import numpy as np

__all__ = ['validate', 'make_profile', 'load', 'save', 'deg_to_px', 'px_to_deg', 'apply']

_FIELDS = {'schemaVersion', 'name', 'pixelSize', 'sizeMm', 'distanceMm', 'gamma', 'lut', 'notes'}


def _numbers(value, name):
    a = np.asarray(value)
    if a.dtype.kind not in 'iuf' or not np.isfinite(a).all():
        raise ValueError(name + ' must contain finite real numbers.')
    return a.astype(float)


def validate(profile):
    """Return an independent, JSON-compatible validated schema-1 profile."""
    if not isinstance(profile, dict) or set(profile) != _FIELDS:
        raise ValueError('Profile fields must be exactly: ' + ', '.join(sorted(_FIELDS)))
    schema = np.asarray(profile['schemaVersion'])
    if schema.ndim != 0 or schema.dtype.kind not in 'iuf' or schema != 1:
        raise ValueError('Unsupported calibration schema version.')
    p = dict(profile)
    p['schemaVersion'] = 1
    for key in ('name', 'notes'):
        if not isinstance(p[key], str):
            raise ValueError(key + ' must be text.')
    for key in ('pixelSize', 'sizeMm'):
        a = _numbers(p[key], key)
        if a.shape != (2,) or (a <= 0).any():
            raise ValueError(key + ' must be [width, height], both positive.')
        if key == 'pixelSize' and (a != np.floor(a)).any():
            raise ValueError('pixelSize must contain whole render pixels.')
        p[key] = a.tolist()
    a = _numbers(p['distanceMm'], 'distanceMm')
    if a.ndim != 0 or a <= 0:
        raise ValueError('distanceMm must be a positive scalar.')
    p['distanceMm'] = float(a)
    g = _numbers(p['gamma'], 'gamma')
    lut = _numbers(p['lut'], 'lut')
    if g.size and lut.size:
        raise ValueError('Supply gamma or lut, not both.')
    if g.size:
        if g.ndim > 1 or g.size not in (1, 3) or (g < .05).any() or (g > 20).any():
            raise ValueError('gamma must be one or three values from .05 to 20.')
        p['gamma'] = g.reshape(-1).tolist()
    else:
        p['gamma'] = []
    if lut.size:
        if lut.ndim != 2 or lut.shape[1] != 3 or not 2 <= len(lut) <= 4096:
            raise ValueError('lut must be 2..4096 rows by 3 channels.')
        if (lut < 0).any() or (lut > 1).any() or (np.diff(lut, axis=0) < 0).any():
            raise ValueError('lut channels must be nondecreasing display values in 0..1.')
        p['lut'] = lut.tolist()
    else:
        p['lut'] = []
    return p


def make_profile(pixel_size, size_mm, distance_mm, *, gamma=None, lut=None, name='', notes=''):
    """Create a profile from measured dimensions/distance and optional SDR transfer data."""
    return validate(dict(schemaVersion=1, name=name, pixelSize=pixel_size, sizeMm=size_mm,
                         distanceMm=distance_mm, gamma=[] if gamma is None else gamma,
                         lut=[] if lut is None else lut, notes=notes))


def load(path):
    with Path(path).expanduser().open(encoding='utf-8') as f:
        return validate(json.load(f))


def save(profile, path):
    """Write a new profile; an existing file is never overwritten."""
    text = json.dumps(validate(profile), allow_nan=False, indent=2) + '\n'
    target = Path(path).expanduser()
    with target.open('x', encoding='utf-8') as f:
        f.write(text)
    return target


def _axis(profile, axis):
    if axis not in ('x', 'y'):
        raise ValueError('axis must be x or y.')
    p = validate(profile)
    i = 0 if axis == 'x' else 1
    return p['distanceMm'], p['pixelSize'][i] / p['sizeMm'][i]


def deg_to_px(profile, degrees, axis='x', *, extent=False):
    """Signed offset from screen center, or centered angular extent if extent=True.

    Offset uses distance*tan(angle); centered width uses 2*distance*tan(angle/2).
    Horizontal/vertical geometry is independent. This is a flat-screen model.
    """
    distance, scale = _axis(profile, axis)
    a = _numbers(degrees, 'degrees')
    if not isinstance(extent, bool) or (extent and (a < 0).any()):
        raise ValueError('extent must be bool; an extent cannot be negative.')
    limit = 180 if extent else 90
    if (np.abs(a) >= limit).any():
        raise ValueError('Angles exceed the flat-screen projection range.')
    factor = 2 if extent else 1
    return factor * distance * np.tan(np.deg2rad(a / factor)) * scale


def px_to_deg(profile, pixels, axis='x', *, extent=False):
    """Inverse of deg_to_px, using the same axis and offset/extent convention."""
    distance, scale = _axis(profile, axis)
    a = _numbers(pixels, 'pixels')
    if not isinstance(extent, bool) or (extent and (a < 0).any()):
        raise ValueError('extent must be bool; an extent cannot be negative.')
    factor = 2 if extent else 1
    return factor * np.rad2deg(np.arctan(a / (scale * distance * factor)))


def apply(w, profile):
    """Apply supplied SDR transfer data after checking actual render dimensions.

    No monitor measurement or mode/brightness change is performed. Geometry-only
    profiles leave the current transfer function alone. HDR transfer calibration
    requires a separate photometric model and is deliberately refused here.
    """
    import psychmetal as pm
    p = validate(profile)
    pm._open(w, 'calibration.apply')
    if pm._S['hdr']:
        raise ValueError('This SDR profile cannot be applied to an HDR session.')
    if list(pm._S['physical_rect'][2:]) != p['pixelSize']:
        raise ValueError('Profile pixel dimensions do not match the render surface.')
    spec = p['gamma'] or p['lut']
    if spec:
        pm.linearize(w, spec)
    return dict(profile=p, transferApplied=bool(spec), physicalMeasurementsVerified=False)
