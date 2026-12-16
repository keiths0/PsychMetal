# Portable calibration profiles and visual-angle geometry

A profile stores measurements supplied by the researcher. PsychMetal cannot infer
viewing distance, the active physical screen area or the panel's light output.
A profile is not a calibration certificate. Keep brightness, display mode and
color-management settings consistent with the measurements that produced it.

Python:

```python
p = pm.calibration.make_profile([1920, 1080], [600, 300], 600,
                                gamma=2.2, name='Example only')
pm.calibration.save(p, 'setup.json')   # creates a NEW file
p = pm.calibration.load('setup.json')
width = pm.calibration.deg_to_px(p, 2, 'x', extent=True)
x_offset = pm.calibration.deg_to_px(p, -5, 'x')
```

MATLAB/Octave:

```matlab
p=PsychMetalCalibration('Create',[1920 1080],[600 300],600, ...
                        struct('gamma',2.2,'name','Example only'));
PsychMetalCalibration('Save',p,'setup.json');
p=PsychMetalCalibration('Load','setup.json');
width=PsychMetalCalibration('DegToPx',p,2,'x',true);
xOffset=PsychMetalCalibration('DegToPx',p,-5,'x',false);
```

The numbers above are illustrative, not measurements of your monitor. Axes may
have different pixel pitches. Coordinates are signed offsets from screen center;
add the center pixel coordinate when positioning a stimulus. The extent flag
means a centered angular width or height. The exact flat-screen formula is
`distance*tan(angle)` for an offset, `2*distance*tan(angle/2)` for an extent.
`px_to_deg` / `PxToDeg` is the corresponding inverse. An off-center object's
angular width should be calculated from its two edge angles, not assumed to be
the centered-extent result. Negative extents, nonfinite values, offsets >=90°
and extents >=180° are refused. Conversion does not round to integer pixels.

Schema 1 fields: schemaVersion, name, pixelSize ([width,height] physical render
pixels), sizeMm ([width,height] active screen area), distanceMm, gamma, lut, notes.
Unknown fields are refused to catch mistakes. gamma is empty or one/three values
from .05 to 20; lut is empty or a nondecreasing 2..4096 x 3 table in 0..1.
Supply one transfer representation, not both. Geometry-only profiles are valid.
JSON profiles are portable between Python, MATLAB and Octave. Save refuses an
existing file; MATLAB/Octave uses atomic no-replace file publication on macOS.

Apply explicitly before drawing:

```python
pm.calibration.apply(w, p)
```

```matlab
PsychMetalCalibration('Apply',w,p);
```

Apply first checks actual render dimensions and refuses HDR sessions: this is an
SDR transfer model. With gamma/lut supplied it calls the existing Linearize path;
without transfer data it leaves the current transfer function unchanged. It does
not switch modes or brightness or check instruments. The whole validated profile
is returned for the experiment record. Different monitor models can share pixel
dimensions: the researcher must select the correct measured profile.

Out of scope: HDR absolute-nits calibration, automatic photometer operation,
head-position tracking, stereo output and device-specific integrations.

These are setup helpers: validate a profile and precompute fixed pixel geometry
before a timed presentation loop rather than repeatedly parsing profiles or files.
