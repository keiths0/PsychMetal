"""psychmetal — native Metal stimulus presentation on Apple silicon, from Python.

The same engine as PsychMetal for MATLAB and Octave, with the same commands.
Each PsychMetal.m command is a function here, named in snake_case, taking the
corresponding arguments and defaults (see API-FREEZE.md for exceptions):

    PsychMetal('OpenWindow', 0, [0 0 0])        pm.open_window(0, [0, 0, 0])
    PsychMetal('FillRect', w, 255, rect)         pm.fill_rect(w, 255, rect)
    PsychMetal('DrawTexture', w, t, [], dst)     pm.draw_texture(w, t, None, dst)
    [vbl,~,~,missed] = PsychMetal('Flip', w)     vbl, _, _, missed, _ = pm.flip(w)

MATLAB's empty [] (use the default) is None here. Colours run 0..255 by default,
as in MATLAB; pm.color_range(w, 1) switches to 0..1.

Conventions that differ from MATLAB, deliberately:
  * Key indices are 0-based. kb_name('ESCAPE') is 40, key_code[40] is Escape,
    and the key column of kb_queue_get_events() holds the same indices.
  * Several rectangles, dot positions and per-item colours keep MATLAB's
    orientation: 4xN, 2xN and 3xN/4xN arrays, one column per item. A 1-D
    array or list is always one item.
  * Images are numpy arrays of shape (H, W) or (H, W, C), C in 1, 3 or 4,
    in any memory layout. Uploads copy pixels into GPU-owned storage;
    layout/type conversion may also need a temporary CPU buffer.
  * Diagnostic and Resolution(s) return dicts instead of structs.

Batching. A drawing call costs microseconds of argument handling however much
it draws, so draw many shapes with one 4xN call (fill_rect, fill_oval,
draw_dots, ...) and many textures with one draw_textures call, rather than one
call per item.

Threading. run(experiment) calls experiment on the main thread, as Octave's
command line does. run(experiment, threaded=True) calls it on a worker thread
while the main thread services AppKit, as MATLAB does; Ctrl-C then closes the
window at the next frame. Other Python threads keep running while flip() and
wait_secs() block, because the engine releases the GIL.

iPhone and iPad. The same engine and the same functions run inside an app
there. The main thread belongs to the app, so an experiment is started with
start(experiment), which returns at once, and ended early with stop(). Fingers
are the mouse: one is the pointer, a second down is button 1, and a third is
the Escape key; touch_events reports every finger as it is. Other keys are
those of an external keyboard.
What a phone does not have reports as much: one display mode, no cursor, no
link report, and a display that is always synchronized.
"""
import atexit as _atexit
import math as _math
import os as _os
import threading as _threading
import time as _time
import warnings as _warnings

import numpy as _np

from . import _psychmetal as _core

__version__ = '0.12.0'
PsychMetalError = _core.PsychMetalError

__all__ = [
    'environment_report', 'export_environment_report', 'play_timeline', 'update_timeline', 'recent_frames',
    'PsychMetalError', 'run', 'version', 'make_stimulus', 'make_mask', 'draw_stimulus', 'create_shader', 'draw_shader', 'close_shader',
    'open_window', 'close', 'make_texture', 'update_texture', 'draw_texture', 'draw_textures', 'draw_masked_texture', 'close_texture',
    'blend_function', 'linearize', 'draw_text', 'text_bounds', 'link_info', 'fill_poly', 'frame_poly', 'clip',
    'push_matrix', 'pop_matrix', 'load_identity', 'translate', 'rotate', 'scale', 'transform',
    'open_export', 'open_offscreen_window', 'queue_flip', 'queue_results', 'queue_cancel', 'mouse_events', 'touch_events',
    'start', 'stop',
    'color_range', 'get_secs', 'wait_secs', 'resolution', 'resolutions', 'screens',
    'rect', 'window_size', 'get_flip_interval', 'background_color', 'get_mouse', 'set_mouse', 'hide_cursor',
    'show_cursor', 'kb_check', 'kb_queue_create', 'kb_queue_start', 'kb_queue_stop',
    'kb_queue_flush', 'kb_queue_release', 'kb_queue_get_events', 'kb_queue_check',
    'kb_queue_status', 'kb_wait', 'kb_name', 'get_image', 'noise_values', 'fill_rect', 'frame_rect',
    'fill_oval', 'frame_oval', 'fill_arc', 'frame_arc', 'draw_arc', 'draw_dots', 'draw_lines', 'draw_gabor', 'draw_noise', 'flip', 'flip_info',
    'grid_anchor', 'next_phase',
    'next_refresh', 'wait_to_draw', 'diagnostic', 'frame_stats',
    'hdr_info', 'hdr_exposure',
    'open_movie', 'transcode_movie', 'prepare_movie', 'movie_frame_times', 'draw_movie_frame', 'play_movie', 'refreshes_per_frame', 'close_movie',
    'start_movie_recording', 'stop_movie_recording', 'movie_sound',
    'propixx', 'propixx_times', 'propixx_status', 'propixx_wake', 'propixx_sleep',
]


def _array(buffer, code, shape):
    dtype = {'d': _np.float64, 'f': _np.float32, '?': _np.bool_, 'B': _np.uint8, 'H': _np.uint16}[code]
    return _np.frombuffer(buffer, dtype=dtype).reshape(shape)


_core.set_array_factory(_array)
_atexit.register(_core.shutdown)

if _core.version() != __version__:
    raise ImportError(f'psychmetal {__version__} found engine {_core.version()}; reinstall psychmetal, or rebuild it with make python.')

# The open window's state, as PsychMetal.m's persistent S.
_S = None
_abort = _threading.Event()
_secure_warned = False


# ----------------------------------------------------------------------------
# Argument checking
# ----------------------------------------------------------------------------

def _fail(message, id=''):
    e = PsychMetalError(message)
    e.id = id
    raise e


def _check(condition, message, *args):
    if not condition:
        _fail(message % args if args else message)


def _warn(id, message):
    _warnings.warn(f'{id}: {message}', stacklevel=3)


# Python shows a warning once per place in the code, so a second route change
# or interruption in the same program went unreported. Each is a new event, and
# MATLAB and Octave report every one: so does Python. A filter of the user's
# own, added later, takes precedence.
_warnings.filterwarnings('always', message='PsychMetal:AudioRoute')


_SCALAR_TYPES = (bool, int, float, _np.bool_, _np.integer, _np.floating)


def _real(x):
    """One real number as a float (a Python or numpy scalar, or a one-element array), else None."""
    if isinstance(x, _SCALAR_TYPES):
        return float(x)
    a = _np.asarray(x)
    return float(a.reshape(-1)[0]) if a.size == 1 and a.dtype.kind in 'biuf' else None


def _number(x, message, ok=None):
    """A finite real number that passes ok, or PsychMetalError(message)."""
    v = _real(x)
    if v is None or not _math.isfinite(v) or (ok is not None and not ok(v)):
        _fail(message)
    return v


def _flag(x, name):
    v = _real(x)
    _check(v in (0.0, 1.0), '%s must be true or false.', name)
    return v == 1.0


def _open(w, what):
    """The window is open and w is its handle."""
    if _S is None:
        _fail('PsychMetal is not open.')
    if _real(w) != _S['buffer']:
        _fail(f'{what} requires the window handle from open_window.')


def _is_window(w):
    v = _real(w)
    return v is not None and (v == _S['buffer'] or v in _S['offscreen'])


def _window_rect(w):
    v = _real(w)
    if v == _S['buffer']:
        return _S['physical_rect'] if _S['propixx'] is None else _S['propixx']['rect']
    return _S['offscreen'][v]


def _target(w, what):
    """The window or offscreen window a drawing function names: draws go into it
    from now on. Returns its rect."""
    if _S is None:
        _fail('PsychMetal is not open.')
    if not _is_window(w):
        _fail(f'{what} requires the window handle from open_window, or one from open_offscreen_window.')
    v = _real(w)
    if v != _S['buffer']:
        want = int(v)
    elif _S['propixx'] is None:
        want = 0
    else:                               # the ProPixx mode: the sub-frame being drawn
        P = _S['propixx']
        want = P['handles'][P['phase']]
    if want != _S['target']:
        _core.set_target(want)
        _S['target'] = want
    return _window_rect(w)


def _check_abort():
    if _abort.is_set():
        raise KeyboardInterrupt


def _is_empty(spec):
    return spec is None or (hasattr(spec, '__len__') and len(spec) == 0)


def _vector(a):
    """A 1-D array, or a 2-D array with one row or column."""
    return a.ndim <= 1 or (a.ndim == 2 and 1 in a.shape)


def _colors(spec, color_range):
    """Grey, RGB or RGBA in color_range: one colour (any vector), or one per
    item as a 3xN/4xN array -> (M, 4) in 0..1, M = 1 or N."""
    if _is_empty(spec):
        return _ONE_WHITE
    s = _np.asarray(spec)
    _check(s.dtype.kind in 'biuf', 'Colours must be real numbers.')
    if _vector(s):
        s = s.reshape(-1, 1)
    k = s.shape[0] if s.ndim == 2 else 0
    if k not in (1, 3, 4):
        _fail('Colour must be scalar grey, RGB or RGBA, optionally one per shape.', 'PsychMetal:Color')
    c = _np.empty((s.shape[1], 4))
    c[:, :3] = s[:3].T
    c[:, 3] = s[3] if k == 4 else color_range
    c /= color_range
    lo, hi = c.min(), c.max()
    _check(_math.isfinite(lo) and _math.isfinite(hi), 'Colour components must be finite.')
    if hi > 1.001:
        _warn('PsychMetal:ColorRange',
              f"A colour component of {hi * color_range:g} exceeds this window's ColorRange of "
              f'{color_range:g} and will be clamped. Set the range with color_range(w, r).')
    return _np.clip(c, 0, 1, out=c) if lo < 0 or hi > 1 else c


_ONE_WHITE = _np.ones((1, 4))
_ONE_WHITE.flags.writeable = False


def _rgba(spec, color_range):
    """Exactly one colour, as (4,) in 0..1."""
    c = _colors(spec, color_range)
    _check(len(c) == 1, 'Colour must be scalar grey, RGB or RGBA.')
    return c[0]


def _rects(spec, message, order=True):
    """[l t r b], or 4xN in MATLAB's orientation -> (N, 4); ordered so that
    left <= right and top <= bottom unless order is False."""
    r = _np.asarray(spec)
    _check(r.dtype.kind in 'biuf', message)
    r = r.reshape(1, -1) if _vector(r) else r.T
    _check(r.ndim == 2 and r.shape[1] == 4 and _math.isfinite(r.sum()), message)
    if not order:
        return r.astype(float)
    out = _np.empty(r.shape)
    _np.minimum(r[:, :2], r[:, 2:], out=out[:, :2])
    _np.maximum(r[:, :2], r[:, 2:], out=out[:, 2:])
    return out


def _values(spec, message, ok=None):
    """One value, or a vector of one per item -> 1-D float array (empty if absent)."""
    if _is_empty(spec):
        return _NONE
    if isinstance(spec, _SCALAR_TYPES):
        v = _np.array([float(spec)])
    else:
        v = _np.asarray(spec)
        _check(v.dtype.kind in 'biuf' and _vector(v), message)
        v = v.astype(float).ravel()
    _check(_math.isfinite(v.sum()) and (ok is None or ok(v)), message)
    return v


_NONE = _np.zeros(0)


def _each(a, n, what):
    """Broadcast one item, or check one per item, along the first axis."""
    if len(a) != n:
        _check(len(a) == 1, 'Supply one %s, or one per item (%d).', what, n)
        a = _np.broadcast_to(a, (n,) + a.shape[1:])
    return a


def _shapes(kind, param, rects, colors, extra=None, turns=None):
    """Queue N shapes: rects, colors and extra (N, 4), colors possibly one row;
    turns (N,) in radians about each one's centre, or None."""
    n = len(rects)
    if n:
        args = (_np.full(n, float(kind)), _np.full(n, param) if _np.ndim(param) == 0 else param, rects,
                _each(colors, n, 'colour'), _np.zeros((n, 4)) if extra is None else _each(extra[None], n, 'x'))
        if turns is None:
            _core.add_shapes(*args)
        else:
            _core.add_shapes(*args, _np.ascontiguousarray(turns, dtype=float))


def _turns(angle, n, what):
    """A drawing function's angle, degrees clockwise, one or one for each of n ->
    radians (n,), or None when there is no turn."""
    if angle is None:
        return None
    a = _values(angle, f'{what}: the angle must be finite degrees, clockwise: one, or one for each.',
                lambda v: (abs(v) <= 1e6).all() and (v.size == 1 or v.size == n))
    if not a.size or not a.any():
        return None
    return _np.broadcast_to(a, (n,)) * (_math.pi / 180)


def _turn(angle, what):
    """A single-object drawing function's angle, degrees clockwise (0 for none)."""
    return 0.0 if angle is None else _number(angle, f'{what}: the angle must be finite degrees, clockwise.',
                                             lambda v: abs(v) <= 1e6)


def _turn_about(degrees, x, y):
    """The transform that turns by degrees, clockwise on the screen, about (x, y)."""
    r = _math.radians(degrees)
    c, s = _math.cos(r), _math.sin(r)
    return (c, s, -s, c, x - c * x + s * y, y - s * x - c * y)


class _Turned:
    """with _Turned(degrees, x, y): draws inside it are turned about (x, y)."""
    __slots__ = ('degrees', 'x', 'y')

    def __init__(self, degrees, x, y):
        self.degrees, self.x, self.y = float(degrees), float(x), float(y)

    def __enter__(self):
        if self.degrees:
            _core.push_transform()
            try:
                _core.multiply_transform(_turn_about(self.degrees, self.x, self.y))
            except BaseException:
                _core.pop_transform()
                raise
        return self

    def __exit__(self, *exc):
        if self.degrees:
            _core.pop_transform()
        return False


# ----------------------------------------------------------------------------
# Window
# ----------------------------------------------------------------------------

class _Opened(tuple):
    """What open_window returns: the tuple (w, rect, ifi), and a context manager
    that closes that window and shows the cursor when its block ends."""
    __slots__ = ()

    def __enter__(self):
        return self

    def __exit__(self, kind, error, trace):
        try:
            if _S is not None and _S['buffer'] == self[0]:
                close(self[0])
        finally:
            show_cursor()
        return False


class _ExportOpened(_Opened):
    """Standalone canvas cleanup does not change display cursor state."""
    __slots__=()
    def __exit__(self, kind, error, trace):
        if _S is not None and _S['buffer']==self[0]: close(self[0])
        return False


def open_window(screen=None, color=None, drawable_count=None, refresh_hz=None, readback=None, bit_depth=None,
                presentation="auto", export_size=None, capture_display=None, hdr=False):
    """w, rect, ifi = open_window([screen, background, drawable_count], refresh_hz=None, readback=None,
    bit_depth=None, presentation='auto', hdr=False)

    screen is a number from screens() (0 the main display); without one the
    window opens on the last display. Colours default to 0..255. Use a fixed
    display refresh mode for timing.
    presentation='displaylink' selects CAMetalDisplayLink pacing (macOS 14 /
    iOS 17+). It supports Flip, but not QueueFlip. The default 'auto' selects
    display link on iOS 17+ and direct otherwise.
    readback=True makes frames readable by get_image. It is a diagnostic mode:
    every frame is copied, so take no timing from it. bit_depth=10 asks for ten
    bits per channel in the frame handed to the display; the default is 8.
    hdr=True selects relative-linear floating-point EDR on a supported display,
    disables capture by default, and preserves values above 1 in float textures
    and readback. See HDR.md; headroom is not calibrated luminance.
    The display is captured while the window is open (capture_display, on by
    default except with hdr): nothing else draws on it, and Mission Control and
    Space switching are off. Control-C or Command-period in the window stops the
    program. capture_display=False is for comparison only.

    As the subject of a with statement the window is closed, and the cursor
    shown, when the block ends, whether it finishes, raises or is interrupted:

        with pm.open_window(0, [0, 0, 0]) as (w, rect, ifi):
            ...
    """
    global _S
    exporting=export_size is not None
    if exporting:
        size=_np.asarray(export_size)
        _check(size.shape==(2,) and size.dtype.kind in 'iuf' and _np.isfinite(size).all() and
               (size==_np.floor(size)).all() and (size>=2).all() and (size<=8192).all() and
               size.prod()<=16777216, 'export_size must be [width,height], 2..8192 and at most 16777216 pixels.')
        _check(screen is None and bit_depth in (None,8) and presentation in ('auto','direct'),
               'Export uses no screen, eight-bit colour and no display link.')
        if refresh_hz is None: refresh_hz=60
    _check(_S is None, 'PsychMetal is already open. Close the existing window first.')
    hdr=_flag(hdr,"hdr")
    _check(not (hdr and exporting), 'HDR needs a display window; export currently writes SDR.')
    capture_display=(not hdr) if capture_display is None else _flag(capture_display,"capture_display")
    scr = -1.0 if screen is None else _number(screen, 'Screen number must be a non-negative integer.',
                                              lambda v: v >= 0 and v == int(v))
    bg = _np.array([0, 0, 0, 1.0]) if color is None else _rgba(color, 255.0)
    count = 3.0 if drawable_count is None else _number(drawable_count, 'Maximum drawable count must be 2 or 3.',
                                                       lambda v: v in (2, 3))
    rb = readback is not None and _flag(readback, 'readback')
    bits = 8 if bit_depth is None else int(_number(bit_depth, 'bitDepth must be 8 or 10.', lambda v: v in (8, 10)))
    _check(isinstance(presentation, str) and presentation in ('auto', 'direct', 'displaylink'),
           "presentation must be 'auto', 'direct' or 'displaylink'.")
    if exporting: presentation='offscreen'
    if presentation == 'auto':
        presentation = 'displaylink' if _core.default_presentation() else 'direct'
    linked = presentation == 'displaylink'
    if hdr:
        _check(bit_depth is None, 'Use hdr=True without an SDR bit_depth override.')
        bits=16
    deep = bits != 8
    args = [scr, count]
    # Trailing arguments are sent only as far as the last one that is not its
    # default. The core takes None for "no refresh override".
    if refresh_hz is not None or rb or deep or linked:
        args.append(None if refresh_hz is None else
                    _number(refresh_hz, 'refreshHz must be 20..1000.', lambda v: 20 <= v <= 1000))
    if rb or deep or linked:
        args.append(rb)
    if deep or linked:
        args.append(bits)
    if linked:
        args.append(True)
    if not capture_display:
        args=[scr,count,refresh_hz,rb,bits,linked,False]
    try:
        if exporting:
            width,height,ifi,point_w,point_h,token=_core.open_export(int(size[0]),int(size[1]),float(refresh_hz),rb)
        else:
            _core.prepare_app()
            width, height, ifi, point_w, point_h, token = _core.open_session(*args)
        _core.set_background_color(*map(float, bg))
        began = _time.perf_counter()
        startup = _np.zeros((0,6)) if exporting else _core.confirm_startup()
        startup_seconds = _time.perf_counter() - began
        link = _np.zeros(6) if exporting else _core.link_info()
    except BaseException:
        try:
            _core.close_session()
        except Exception:
            pass
        raise
    print(f'PsychMetal: {int(width)}x{int(height)} at {1 / ifi:.3f} Hz. {presentation} Metal presentation, no OpenGL.')
    print('PsychMetal: colours run 0-255, as Screen. pm.color_range(w, 1) for 0-1.')
    if deep:
        print('PsychMetal: 10 bits per channel requested. Whether the panel shows them is not checked.')
    if rb:
        print('PsychMetal: readback is on. Every frame is copied for get_image; do not take timing from this session.')
    if link[4] == 1:
        print(f'PsychMetal: this picture needs {link[3]:.1f} Gbit/s and the display link carries {link[2]:.1f}, '
              'so the link is\nPsychMetal: compressed (DSC). Fine detail that changes can alter static detail '
              'near it. See README.')
    display_rect = _np.array([0.0, 0.0, width, height])
    _S = dict(buffer=token, ifi=ifi, color_range=255.0, textures={}, movies={}, shaders=set(),
              logical_rect=_np.array([0.0, 0.0, point_w, point_h]), physical_rect=display_rect.copy(),
              bg_color=bg, startup_history=startup, startup_seconds=startup_seconds,
              presentation=presentation, drawable_count=count, readback=rb, bit_depth=bits, hdr=hdr, blend='alpha',
              linearize=None, offscreen={}, target=0, clip=None, last_vbl_confirmed=False,
              last_queue_ms=float('nan'), last_flip_ms=float('nan'), flip_count=0, slip_count=0,
              last_slip_flip=float('nan'), last_slip_refreshes=0.0, propixx=None, propixx_last=None)
    return (_ExportOpened if exporting else _Opened)((token, display_rect, ifi))


def open_export(width, height, refresh_hz=60, color=None, readback=False):
    """Open a standalone Metal export canvas, with no fullscreen window/display.

    Use ordinary drawing calls and Flip with start_movie_recording(clock='virtual').
    No physical presentation is claimed. Requires a Metal GPU; readback=True also
    enables get_image. Dimensions are 2..8192, at most 16,777,216 pixels. The rate
    is the movie timeline's nominal refresh rate, independent of any display.
    """
    return open_window(color=color,refresh_hz=refresh_hz,readback=readback,
                       presentation='direct',export_size=(width,height))


_environment_observer = None  # explicit, app-scoped capture at session close


def close(w):
    """close(w) releases the session. Queued work is cancelled. With an offscreen
    window's handle it closes that offscreen window only."""
    global _S
    if _S is not None and _real(w) in _S['offscreen']:
        close_texture(_S['buffer'], w)
        return
    _open(w, 'close')
    if _environment_observer is not None:
        try:
            _environment_observer(w)
        except Exception:
            pass  # report collection must not prevent native session cleanup
    # A refused close (another thread's call holds the engine) leaves the
    # session open, so the module keeps its state until the close succeeds.
    movie_sounds = [h for m in _S['movies'].values() for h in m['sounds'].values()]
    P = _S['propixx']
    _core.close_session()
    if P is not None and P['restore'] is not None:
        _propixx_program(P['restore'], 'auto')
    _S = None
    for h in movie_sounds:          # sounds outlive the window; a movie's go with it
        try:
            _core.close_sound(h)
        except Exception:
            pass


def version():
    """The package version string, which the engine must match."""
    return __version__


# ----------------------------------------------------------------------------
# Textures
# ----------------------------------------------------------------------------

def _texture(tex):
    h = _real(tex)
    _check(h is not None and _math.isfinite(h), 'Invalid texture handle.')
    _check(h in _S['textures'], 'Unknown texture handle.')
    return int(h)


def _image_size(image):
    """(width, height, width, height), the divisor that normalises a source rect."""
    w, h = (image.shape[1] if image.ndim > 1 else 1), image.shape[0]
    return (w, h, w, h)


def make_texture(w, image):
    """tex = make_texture(w, image). Dense (H, W), (H, W, 3) or (H, W, 4): uint8
    uses 0..255; float32, float64 and bool use 0..1. Finite values clamp."""
    _open(w, 'make_texture')
    image = _np.asarray(image)
    handle = _core.make_texture(image)
    _S['textures'][handle] = _image_size(image)
    return handle


def update_texture(w, tex, image, rect=None):
    """update_texture(w, tex, image) replaces a texture's image, keeping its handle.

    update_texture(w, tex, image, rect) replaces only rect, [left, top, right,
    bottom] in whole texture pixels and the size of the image, in place: use it
    to change a small part of a large texture. The image must have the
    texture's kind (uint8 or bool, or float) and channel count."""
    _open(w, 'update_texture')
    h = _texture(tex)
    image = _np.asarray(image)
    if rect is None:
        _core.update_texture(h, image)
        _S['textures'][h] = _image_size(image)
        return
    message = 'The update_texture rect must be [left top right bottom] in whole texture pixels, the size of the image.'
    r = _np.asarray(rect)
    _check(r.dtype.kind in 'biuf' and r.size == 4 and image.ndim >= 1, message)
    r = r.astype(float).reshape(-1)
    iw, ih = _image_size(image)[:2]
    _check(_math.isfinite(r.sum()) and (r == _np.fix(r)).all() and r[2] - r[0] == iw and r[3] - r[1] == ih, message)
    _core.update_texture(h, image, r[0], r[1])


def draw_texture(w, tex, src_rect=None, dst_rect=None, angle=None, filter_mode=None,
                 global_alpha=None, modulate_color=None):
    """draw_texture(w, tex[, src_rect, dst_rect, angle, filter_mode, global_alpha, modulate_color])

    Rectangles are in pixels; angle in degrees; filter_mode 0 nearest or 1
    linear (default). global_alpha and modulate_color use the colour range.
    The default dst_rect is the source at native size, centred in the window.
    One texture of draw_textures, which takes the same arguments."""
    draw_textures(w, tex, src_rect, dst_rect, angle, filter_mode, global_alpha, modulate_color)


def draw_masked_texture(w, tex, mask=None, src_rect=None, dst_rect=None, angle=0,
                        filter_mode=1, global_alpha=None, modulate_color=None, coverage=None):
    """Draw a still image through analytic and/or one-channel texture coverage.

    Coordinates, angles, tint and alpha follow draw_texture. Crops must lie
    inside the source and have positive size. The mask covers the destination,
    rotating with it; cropping the image does not crop the mask. Source alpha,
    tint alpha, image coverage and analytic coverage multiply. Texture versions
    and mask parameters are captured at draw time. No CPU image rescaling.
    """
    _check_abort()
    _check(_S is not None and _is_window(w), 'draw_masked_texture requires a window.')
    h=_texture(tex);size=_np.asarray(_S['textures'][h],dtype=float)
    src=_np.array([0.,0.,size[2],size[3]]) if _is_empty(src_rect) else _rects(src_rect,_RECT_MESSAGE,order=False).reshape(-1)
    _check(src.size==4 and (src>=0).all() and (src<=size).all(), 'Crop must be inside the source image.')
    _check(src[2]>src[0] and src[3]>src[1], 'Crop must have positive size.')
    if _is_empty(dst_rect):
        target=_window_rect(w);centre=(_np.asarray(target[:2])+target[2:])/2
        half=(src[2:]-src[:2])/2;dst=_np.r_[centre-half,centre+half]
    else: dst=_rects(dst_rect,_RECT_MESSAGE,order=False).reshape(-1)
    _check(dst.size==4 and abs(dst).max()<=1e6 and dst[2]>dst[0] and dst[3]>dst[1], 'Destination must be one bounded positive rectangle.')
    a=0.0 if angle is None else _number(angle,'Angle must be finite and bounded.',lambda v: abs(v)<=1e6)
    f=1.0 if filter_mode is None else _number(filter_mode,_FILTER_MESSAGE,lambda v: v in (0,1))
    tint=_colors(modulate_color,_S['color_range']).reshape(-1).copy()
    _check(tint.size==4,'Supply one tint colour.')
    if global_alpha is not None:
        tint[3]*=_number(global_alpha,'Alpha must be inside ColorRange.',lambda v: 0<=v<=_S['color_range'])/_S['color_range']
    if isinstance(mask,tuple):
        _check(coverage is None,'Supply an analytic mask only once.')
        coverage,mask=mask,None
    c=None if coverage is None else _mask_parameters(coverage)
    m=0 if mask is None else _texture(mask)
    p=_np.r_[src/size,dst,tint,_math.radians(a),f]
    _target(w,'draw_masked_texture')
    if c is None: _core.draw_masked_texture(h,p,m)
    else: _core.draw_masked_texture(h,p,m,c)


_FILTER_MESSAGE = ("filter_mode must be 0 (nearest) or 1 (bilinear), one or one per texture; Screen's "
                   'mipmap and oversampled modes 2-4 have no Metal equivalent.')


def draw_textures(w, texs, src_rects=None, dst_rects=None, angles=None, filter_modes=None,
                  global_alphas=None, modulate_colors=None):
    """draw_textures(w, texs[, src_rects, dst_rects, angles, filter_modes, global_alphas, modulate_colors])

    Many textures in one call, as Screen('DrawTextures'), drawn in order. Each
    argument is one value for every draw or one per draw: texs a handle or a
    sequence of handles, rectangles [l t r b] or 4xN, angles, filter modes and
    global alphas scalars or length N, colours one colour or 3xN/4xN. Defaults
    as draw_texture. Every draw is checked before any is queued."""
    target_rect = _target(w, 'draw_textures')
    h = _values(texs, 'Invalid texture handle.')
    _check(h.size, 'Invalid texture handle.')
    sizes = [_S['textures'].get(x) for x in h.tolist()]
    _check(None not in sizes, 'Unknown texture handle.')
    whwh = _np.array(sizes, dtype=float)                                # (k, 4) texture w, h, w, h
    src = None if _is_empty(src_rects) else _rects(
        src_rects, 'src_rect must be [left top right bottom] in texture pixels, or 4xN.', order=False)
    dst = None if _is_empty(dst_rects) else _rects(
        dst_rects, 'dst_rect must be [left top right bottom] in window pixels, or 4xN.')
    ang = _values(angles, 'The rotation angle must be finite: one, or one per texture.')
    fm = _values(filter_modes, _FILTER_MESSAGE, lambda v: set(v.tolist()) <= {0.0, 1.0})
    ga = _values(global_alphas, 'global_alpha must be finite: one, or one per texture.')
    tint = _colors(modulate_colors, _S['color_range'])
    n = max(len(h), 0 if src is None else len(src), 0 if dst is None else len(dst), len(ang), len(fm), len(ga),
            len(tint))
    h, whwh, tint = _each(h, n, 'texture'), _each(whwh, n, 'texture'), _each(tint, n, 'colour')
    if src is None:
        src = _np.zeros((n, 4))
        src[:, 2:] = whwh[:, 2:]
    src = _each(src, n, 'src_rect')
    if dst is None:                     # native size, centred in what is drawn into
        pr = target_rect
        centre = _np.array([(pr[0] + pr[2]) / 2, (pr[1] + pr[3]) / 2])
        half = _np.abs(src[:, 2:] - src[:, :2]) / 2
        dst = _np.hstack([centre - half, centre + half])
    dst = _each(dst, n, 'dst_rect')
    if ga.size:
        g = ga / _S['color_range']
        out = _np.flatnonzero((g > 1.001) | (g < -0.001))
        if out.size:
            _warn('PsychMetal:ColorRange', f"globalAlpha of {ga[out[0]]:g} is outside this window's ColorRange "
                                           f"of {_S['color_range']:g} and will be clamped.")
        tint = _np.array(tint)
        tint[:, 3] *= _each(_np.clip(g, 0, 1), n, 'global_alpha')
    # Rectangles and tints cross as (N, 4): the transpose of MATLAB's 4xN, same memory.
    _core.draw_textures(h, src / whwh, dst,
                        _each(ang if ang.size else _ZERO1, n, 'angle') * (_math.pi / 180), tint,
                        _each(fm if fm.size else _ONE1, n, 'filter_mode'))


_ZERO1, _ONE1, _ZERO2 = _np.zeros(1), _np.ones(1), _np.zeros(2)
_KEEP_CLIP = object()


def close_texture(w, tex):
    """close_texture(w, tex); handles expire permanently."""
    _open(w, 'close_texture')
    h = _texture(tex)
    _core.close_texture(h)
    del _S['textures'][h]
    _S['offscreen'].pop(h, None)
    if _S['target'] == h:
        _S['target'] = 0


_BLEND_MODES = ('alpha', 'add', 'copy')


def blend_function(w, mode=None):
    """old = blend_function(w[, 'alpha' | 'add' | 'copy']) sets how what is drawn from
    now on combines with what is already there. 'alpha' (the default) covers it
    in proportion to alpha; 'add' adds colour times alpha to it, so overlapping
    draws sum; 'copy' replaces it, alpha included, which is how to clear an
    offscreen window to transparent. The mode is kept across flip."""
    if _S is None or not _is_window(w):
        _open(w, 'blend_function')
    old = _S['blend']
    if mode is not None:
        m = mode.lower() if isinstance(mode, str) else None
        _check(m in _BLEND_MODES, "The blend mode must be 'alpha', 'add' or 'copy'.")
        _core.set_blend_mode(_BLEND_MODES.index(m))
        _S['blend'] = m
    return old


def clip(w, rect=_KEEP_CLIP):
    """old = clip(w, rect) confines everything drawn from now on to rect, [left, top,
    right, bottom] in whole pixels of what is drawn into. clip(w, None) ends it;
    clip(w) only reports it."""
    if _S is None or not _is_window(w):
        _open(w, 'clip')
    old = _S['clip']
    if rect is _KEEP_CLIP:
        return old
    if _is_empty(rect):
        _core.set_clip()
        _S['clip'] = None
        return old
    r = _np.asarray(rect)
    _check(r.dtype.kind in 'biuf' and r.size == 4, 'The clip rect must be [left top right bottom] in whole pixels.')
    r = r.astype(float).reshape(-1)
    _core.set_clip(tuple(r.tolist()))
    _S['clip'] = r
    return old


def _transform_target(w, what):
    _target(w, what)


def push_matrix(w):
    """push_matrix(w) saves the transform of what is drawn into w (the window
    or an offscreen window); pop_matrix(w) restores it. 64 deep at most."""
    _transform_target(w, 'push_matrix')
    _core.push_transform()


def pop_matrix(w):
    """pop_matrix(w) restores the transform push_matrix(w) saved last."""
    _transform_target(w, 'pop_matrix')
    _core.pop_transform()


def load_identity(w):
    """load_identity(w): no transform for what is drawn into w from now on."""
    _transform_target(w, 'load_identity')
    _core.set_transform((1.0, 0.0, 0.0, 1.0, 0.0, 0.0))


def translate(w, tx, ty, tz=0):
    """translate(w, tx, ty): everything drawn into w from now on is moved by
    (tx, ty) pixels: each
    translate, rotate and scale applies to the coordinates before those
    already in force. tz, for Screen's arguments, must be 0."""
    _transform_target(w, 'translate')
    m = 'translate takes finite tx and ty in pixels (and tz, which must be 0).'
    x, y = _number(tx, m), _number(ty, m)
    _check(_number(tz, m) == 0, m)
    _core.multiply_transform((1.0, 0.0, 0.0, 1.0, x, y))


def rotate(w, angle, rx=0, ry=0, rz=1):
    """rotate(w, angle): everything drawn into w from now on is turned by angle
    degrees, clockwise on the screen, about [0, 0] of the coordinates in force:
    translate to a point first to turn about it. The axis, for Screen's
    arguments, must be [0, 0, 1] (or [0, 0, -1], which turns the other way)."""
    _transform_target(w, 'rotate')
    m = 'rotate takes w and an angle in degrees, clockwise (and the axis, which must be [0, 0, 1]).'
    a = _number(angle, m, lambda v: abs(v) <= 1e6)
    x, y, z = (_number(v, m) for v in (rx, ry, rz))
    _check(x == 0 and y == 0 and z != 0, m)
    _core.multiply_transform(_turn_about(a if z > 0 else -a, 0.0, 0.0))


def scale(w, sx, sy, sz=1):
    """scale(w, sx, sy): everything drawn into w from now on is scaled by sx
    and sy about [0, 0] of the coordinates in force; pens and line widths scale
    with it. sz, for Screen's arguments, must be 1."""
    _transform_target(w, 'scale')
    m = 'scale takes finite sx and sy (and sz, which must be 1).'
    x, y = _number(sx, m), _number(sy, m)
    _check(_number(sz, m) == 1, m)
    _core.multiply_transform((x, 0.0, 0.0, y, 0.0, 0.0))


def transform(w):
    """m = transform(w): the transform of what is drawn into w, as a tuple
    (a, b, c, d, tx, ty): x' = a*x + c*y + tx, y' = b*x + d*y + ty. Shapes, text,
    textures, stimuli, shaders and polygons are transformed; clip rects, the
    mouse and text_bounds are not."""
    _transform_target(w, 'transform')
    return _core.transform()


def open_offscreen_window(w, color=None, rect=None):
    """woff, rect = open_offscreen_window(w[, color, rect]) makes a window that is not shown.

    Draw into it with any drawing function by giving woff in place of w; what is
    drawn stays until it is drawn over. Then draw_texture(w, woff, ...) draws
    it, as a texture, as often as you like. color is what it holds at first
    (default the window's background); an alpha of 0 makes it transparent. rect
    gives its size (default the window's; in the ProPixx mode, a sub-frame's).
    It holds half-float values, so nothing drawn into it is rounded. Where it is
    partly transparent, drawing
    it gives what the draws made into it would have given if made there
    directly, soft edges included, and a global alpha applies to all of it.
    close(woff) or close_texture frees it."""
    _open(w, 'open_offscreen_window')
    rgba = _S['bg_color'] if color is None else _rgba(color, _S['color_range'])
    if rect is None:
        r = _window_rect(w)            # the window's size; in the ProPixx mode, a sub-frame's
    else:
        r = _np.asarray(rect)
        _check(r.dtype.kind in 'biuf' and r.size == 4 and _np.isfinite(r.astype(float)).all(),
               'The offscreen window rect must be [left top right bottom] in whole pixels.')
        r = r.astype(float).reshape(-1)
    width, height = float(r[2] - r[0]), float(r[3] - r[1])
    handle = _core.open_offscreen(width, height, tuple(map(float, rgba)))
    own = _np.array([0.0, 0.0, width, height])
    _S['offscreen'][handle] = own
    _S['textures'][handle] = (width, height, width, height)
    return handle, own.copy()


_KEEP = object()


def linearize(w, spec=_KEEP):
    """old = linearize(w, gamma) makes every colour and texture value linear light
    for a display whose light is its input raised to gamma (one value, or
    [r, g, b]). Drawing and blending then happen in a 16-bit float frame and a
    last pass writes display values. linearize(w, table) takes an (N, 3) table
    instead: the display value 0..1 for each of N evenly spaced linear values.
    linearize(w, None) turns it off; linearize(w) only reports the setting.

    It costs one more full-screen pass per frame. The gamma or table must come
    from a photometer; psychmetal does not measure the display."""
    _open(w, 'linearize')
    old = _S['linearize']
    if spec is _KEEP:
        return old
    message = ("linearize takes the display's gamma (one value or [r g b], each 0.05 to 20), an (N, 3) table "
               'of display values 0..1 with N from 2 to 4096, or None to turn it off.')
    if _is_empty(spec):
        _core.set_gamma(1.0, 1.0, 1.0)
        _S['linearize'] = None
        return old
    a = _np.asarray(spec)
    _check(a.dtype.kind in 'biuf' and a.ndim <= 2 and _np.isfinite(a.astype(float)).all(), message)
    a = a.astype(float)
    if a.size in (1, 3) and _vector(a):
        g = _np.broadcast_to(a.reshape(-1), (3,))
        _check(((g >= 0.05) & (g <= 20)).all(), message)
        # The display raises its input to gamma, so the frame is raised to 1 / gamma.
        _core.set_gamma(*(1.0 / g).tolist())
    else:
        _check(a.ndim == 2 and a.shape[1] == 3 and 2 <= a.shape[0] <= 4096 and a.min() >= 0 and a.max() <= 1, message)
        a = _np.ascontiguousarray(a)
        _core.set_gamma_table(a)
    _S['linearize'] = a.copy()
    return old


def hdr_info(w):
    """Current/potential EDR headroom and relative-linear output units.

    Query outside the timed loop; brightness and power settings change headroom.
    """
    _open(w, 'hdr_info')
    return _core.hdr_info()


def hdr_exposure(w, stops=0):
    """Scale HDR output by 2**stops, -16..16. This does not set absolute nits."""
    _open(w, 'hdr_exposure')
    return _core.set_hdr_exposure(stops)


def _text_args(text, size, font, wrap_width):
    _check(isinstance(text, str), 'The text must be a string.')
    pr = _S['physical_rect']
    px = float(_math.floor((pr[3] - pr[1]) / 30 + 0.5)) if size is None else _number(
        size, 'The text size must be a positive number of pixels.', lambda v: v > 0)
    _check(font is None or isinstance(font, str), 'The font must be a name.')
    wrap = _math.inf if wrap_width is None else _number(
        wrap_width, 'The wrap width must be a positive number of pixels.', lambda v: v > 0)
    return text, font or '', px, wrap


def _layout(text, font, px, wrap):
    """(lines, sizes, ascent): split at newlines and, with a finite wrap width,
    between words, each line measured; the engine does it, as for MATLAB."""
    return _core.layout_text(text, font, px, float(wrap))


def _block(sizes, px):
    """(width, height) of the lines together, and the distance from one line's top to the next."""
    pitch = _math.floor(1.3 * px + 0.5)
    return max(w for w, _ in sizes), (len(sizes) - 1) * pitch + max(h for _, h in sizes), pitch


def text_bounds(w, text, size=None, font=None, wrap_width=None):
    """(rect, ascent) = text_bounds(w, text[, size, font, wrap_width]) measures text
    without drawing it: rect is [0, 0, width, height] in pixels."""
    if _S is None or not _is_window(w):
        _open(w, 'text_bounds')
    text, font, px, wrap = _text_args(text, size, font, wrap_width)
    _, sizes, ascent = _layout(text, font, px, wrap)
    width, height, _ = _block(sizes, px)
    return _np.array([0.0, 0.0, width, height]), ascent


def draw_text(w, text, x=None, y=None, color=None, size=None, font=None, wrap_width=None, angle=None):
    """(rect, ascent) = draw_text(w, text[, x, y, color, size, font, wrap_width]) draws
    text with its top left at (x, y) in pixels; None for x centres each line and
    None for y centres the block. Newlines separate lines, and wrap_width
    (pixels) breaks lines between words. size is in pixels (default a thirtieth
    of the window height); font is a name (default Helvetica). rect is where it
    was drawn.

    Text is drawn in order with everything else. Each new line, font or size is
    rendered once and kept. angle turns it about (x, y), or about the middle where
    it is centred, in degrees clockwise; rect is then where it would have been."""
    pr = _target(w, 'draw_text')
    turn = _turn(angle, 'draw_text')
    text, font, px, wrap = _text_args(text, size, font, wrap_width)
    message = 'The text position must be finite, in window pixels; None centres it.'
    left, top = [None if v is None else _number(v, message) for v in (x, y)]
    lines, sizes, ascent = _layout(text, font, px, wrap)
    width, height, pitch = _block(sizes, px)
    if top is None:
        top = float(_math.floor((pr[1] + pr[3]) / 2 - height / 2 + 0.5))
    rgba = tuple(map(float, _rgba(color, _S['color_range'])))
    drawn = []
    pivot = ((pr[0] + pr[2]) / 2 if left is None else left, (pr[1] + pr[3]) / 2 if y is None else top)
    with _Turned(turn, *pivot):
        for k, (line, (line_w, line_h)) in enumerate(zip(lines, sizes)):
            if not line:
                continue
            lx = float(_math.floor((pr[0] + pr[2]) / 2 - line_w / 2 + 0.5)) if left is None else left   # each line centred
            ly = top + k * pitch
            _core.draw_text(line, font, px, lx, ly, rgba)
            l, t = _math.floor(lx + 0.5), _math.floor(ly + 0.5)
            drawn.append((l, t, l + line_w, t + line_h))
    d = _np.array(drawn, dtype=float)
    return _np.array([d[:, 0].min(), d[:, 1].min(), d[:, 2].max(), d[:, 3].max()]), ascent


def _polygon(w, what, color, points, pen, angle):
    _target(w, what)
    turn = _turn(angle, what)
    message = 'The points must be (N, 2), one [x, y] per row, with at least three.'
    p = _np.asarray(points)
    _check(p.dtype.kind in 'biuf' and p.ndim == 2 and _np.isfinite(p.astype(float)).all(), message)
    if p.shape[1] != 2 and p.shape[0] == 2:          # 2xN, as draw_dots takes
        p = p.T
    _check(p.shape[1] == 2 and p.shape[0] >= 3, message)
    p = _np.ascontiguousarray(p, dtype=float)
    c = (p.min(axis=0) + p.max(axis=0)) / 2      # turned about its bounding box's centre
    with _Turned(turn, c[0], c[1]):
        _core.draw_polygon(p, tuple(map(float, _rgba(color, _S['color_range']))), pen)


def fill_poly(w, color, points, angle=None):
    """fill_poly(w, color, points[, angle]) fills a polygon: points is (N, 2), one [x, y] per
    row, closed automatically, concave or self-crossing as you like (even-odd
    rule). Drawn on the GPU and antialiased; the cost grows with the number of
    points times the pixels the polygon covers. angle turns it about its bounding
    box's centre, in degrees clockwise."""
    _polygon(w, 'fill_poly', color, points, 0.0, angle)


def frame_poly(w, color, points, pen_width=None, angle=None):
    """frame_poly(w, color, points[, pen_width]) strokes a polygon's outline, pen_width
    pixels wide (default 1), centred on its edges, with round corners. Drawn on
    the GPU and antialiased."""
    pen = 1.0 if pen_width is None else _number(pen_width, 'Pen width must be positive.', lambda v: v > 0)
    _polygon(w, 'frame_poly', color, points, pen, angle)


def link_info(w):
    """The DisplayPort link to the display, as a dict: lanes, laneGbps, payloadGbps
    (what it can carry), pixelGbps (what this window needs) and compressed, which
    is 1 when the picture cannot fit and the link must be using Display Stream
    Compression. Values are nan when the link cannot be identified. Under
    compression, changing fine detail alters static detail near it.

    Best effort: macOS documents no interface for this, so it is read from IO
    registry entries that can change with any system update."""
    _open(w, 'link_info')
    return dict(zip(('lanes', 'laneGbps', 'payloadGbps', 'pixelGbps', 'compressed'), _core.link_info()))


# ----------------------------------------------------------------------------
# Window properties and time
# ----------------------------------------------------------------------------

def color_range(w, new_range=None):
    """old = color_range(w[, new_range])."""
    _open(w, 'color_range')
    old = _S['color_range']
    if new_range is not None:
        _S['color_range'] = _number(new_range, 'ColorRange must be a positive scalar.', lambda v: v > 0)
    return old


def get_secs():
    """Engine seconds; logical during virtual recording. Device diagnostics stay physical."""
    return _core.now()


def wait_secs(secs, until_time=None):
    """wait_secs(seconds) or wait_secs('UntilTime', deadline) -> time on return.
    Sleeps as a real-time (time-constraint) thread, then spins an adaptive
    0.5..20 ms margin; for relaxed waits use time.sleep. stop() and
    Ctrl-C end a long wait early with KeyboardInterrupt."""
    if isinstance(secs, str):
        _check(secs.lower() == 'untiltime', "The only string form is wait_secs('UntilTime', t).")
        deadline = _number(until_time, 'The deadline must be a finite scalar.')
    else:
        _check(until_time is None, 'wait_secs takes one duration.')
        deadline = _core.now() + _number(secs, 'The duration must be a finite scalar.')
    _check_abort()
    # The bulk of a long wait is an interruptible sleep; the native wait does
    # the last 25 ms, where its spin margin gives the precise return time.
    coarse = deadline - _core.now() - 0.025
    if coarse > 0 and _abort.wait(coarse):
        raise KeyboardInterrupt
    return _core.wait_until(deadline)


def _screen(screen):
    return -1.0 if screen is None else _number(screen, 'Screen number must be a non-negative integer.',
                                               lambda v: v >= 0 and v == int(v))


def _modes(screen):
    return [dict(width=r[0], height=r[1], pixelWidth=r[2], pixelHeight=r[3], hz=r[4])
            for r in _core.modes(_screen(screen))]


def resolution(screen=None, width=None, height=None, refresh_hz=None):
    """old = resolution(screen[, width, height]) queries or sets point dimensions
    with no window open. Supply both width and height. Optional refresh_hz selects
    a reported fixed mode within 0.01 Hz; hz=0 in queries means unknown/variable."""
    _check((width is None) == (height is None), 'Supply both width and height.')
    _check(refresh_hz is None or width is not None, 'Supply width and height when selecting refresh_hz.')
    hz = 0 if refresh_hz is None else _number(refresh_hz, 'refresh_hz must be positive.', lambda v: v > 0)
    old = _modes(screen)[0]
    if width is not None:
        _core.set_mode(_screen(screen), float(width), float(height), hz)
    return old


def resolutions(screen=None):
    """List of display modes: dicts with width, height (points), pixelWidth, pixelHeight, hz."""
    return _modes(screen)


def screens():
    """The active displays, as Screen('Screens'): a list of dicts with index (the number
    open_window takes, 0 the main display, the one with the menu bar), name, width and
    height (points), pixelWidth, pixelHeight, hz (0: unknown or variable), main and
    builtIn. open_window with no screen opens on the last one."""
    return [dict(index=int(r[0]), name=r[1], width=r[2], height=r[3], pixelWidth=r[4], pixelHeight=r[5],
                 hz=r[6], main=bool(r[7]), builtIn=bool(r[8])) for r in _core.screens()]


def rect(w):
    """The rect [0 0 width height] in pixels of the window, or of an offscreen window."""
    if _S is None or not _is_window(w):
        _open(w, 'rect')
    return _window_rect(w).copy()


def window_size(w):
    """(width, height) in pixels of the window, or of an offscreen window."""
    if _S is None or not _is_window(w):
        _open(w, 'window_size')
    r = _window_rect(w)
    return r[2] - r[0], r[3] - r[1]


def get_flip_interval(w):
    """The period measured from confirmed frames once 30 are in, else the nominal period."""
    _open(w, 'get_flip_interval')
    anchor, period, samples = _core.grid_anchor()
    return period if samples >= 30 and _math.isfinite(period) and period > 0 else _S['ifi']


def background_color(w, color):
    """background_color(w, color) -> the RGBA it set, 0..1."""
    _open(w, 'background_color')
    bg = _rgba(color, _S['color_range'])
    if _S['propixx'] is None:           # in the ProPixx mode each sub-frame starts as it
        _core.set_background_color(*map(float, bg))
    _S['bg_color'] = bg
    return bg


# ----------------------------------------------------------------------------
# Input
# ----------------------------------------------------------------------------

def mouse_events(w):
    """(events, dropped) = mouse_events(w): mouse-button presses and releases since the
    last call, one row each: [time, button, pressed, x, y], button 1 left, 2 right,
    3 centre, x and y in window pixels. The time is the one the event carries,
    not when it was read. The first call starts listening and returns nothing,
    so call it once before the trial."""
    _check_abort()
    _open(w, 'mouse_events')
    return _core.mouse_events()


def touch_events(w):
    """(events, dropped) = touch_events(w): what fingers on a touch screen or a
    trackpad have done since the last call, or since the window opened, one row
    each: [time, finger, phase, x, y]. phase is 0 for a finger going down, 1 for
    each movement the system sampled, 2 for its lifting and 3 for the system
    taking it over. finger numbers the fingers that are down, from 1. The time
    is the one the event carries. x and y are in window pixels: on a touch
    screen where the finger is; on a trackpad the finger's place on the trackpad
    as a place in the window, the trackpad's corners being the window's.

    On an iPhone or iPad fingers are also the mouse and one key, so that a
    program written for those runs unchanged: one finger is the pointer
    (get_mouse), a second finger down is button 1 (get_mouse, mouse_events), and
    a third is the Escape key (kb_check, the keyboard queue). On a Mac the first
    call starts listening and returns nothing, as mouse_events does, and the
    trackpad's contacts arrive only while the pointer is over the window and the
    program is the active application."""
    _check_abort()
    _open(w, 'touch_events')
    return _core.touch_events()


def get_mouse(w):
    """(x, y, buttons) in window pixels; buttons is bool[3]: left, right, centre."""
    _check_abort()
    _open(w, 'get_mouse')
    x, y, b = _core.mouse()
    return x, y, _np.array(b, dtype=bool)


def set_mouse(w, x, y):
    """Move the cursor to (x, y) in window pixels. A hidden cursor stays hidden."""
    _check_abort()
    _open(w, 'set_mouse')
    message = 'set_mouse x and y must be finite real numbers, in window pixels.'
    _core.set_mouse(_number(x, message), _number(y, message))


def hide_cursor():
    """Hide the mouse cursor. get_mouse keeps reporting its position."""
    _core.set_cursor_visible(False)


def show_cursor():
    """Show the mouse cursor again."""
    _core.set_cursor_visible(True)


def kb_check():
    """(key_is_down, secs, key_code): key_code is bool[256], index = HID usage - 1.
    There is no device number: macOS merges every keyboard into one state."""
    global _secure_warned
    _check_abort()
    down, secs, key_code, secure_pid = _core.keys()
    if secure_pid != 0 and not _secure_warned:
        _secure_warned = True
        owner = f' (pid {int(secure_pid)})' if secure_pid > 0 else ''
        _warn('PsychMetal:SecureInput',
              f'Secure event input is active{owner}; keyboard state may be suppressed. Exit the password '
              'field or application holding it. kb_queue_status provides an on-demand owner-PID lookup. '
              'Warned once per session.')
    return down, secs, key_code


def kb_queue_create(key_mask=None, poll_interval=None):
    """kb_queue_create([key_mask256, poll_seconds]). The mask is indexed like key_code."""
    mask = _np.ones(256) if key_mask is None else _np.asarray(key_mask)
    _check(mask.dtype.kind in 'biuf' and mask.size == 256 and _np.isfinite(mask.astype(float)).all(),
           'keyMask must have 256 finite real entries.')
    interval = 0.002 if poll_interval is None else _number(poll_interval, 'pollInterval must be .001 to .1 seconds.',
                                                           lambda v: 0.001 <= v <= 0.1)
    _core.kb_queue_create(mask.astype(float).ravel(), interval)


def kb_queue_start():
    """Start background key polling on the queue from kb_queue_create; starting again is harmless."""
    _core.kb_queue_start()


def kb_queue_stop():
    """Stop polling; events are preserved."""
    _core.kb_queue_stop()


def kb_queue_flush():
    """Clear events and summaries, discarding scans that overlap the flush."""
    _core.kb_queue_flush()


def kb_queue_release():
    """Stop and free the keyboard queue; releasing when there is none is harmless."""
    _core.kb_queue_release()


def kb_queue_get_events():
    """(events, dropped): events is an n x 3 array [detection time, key index, pressed].
    Times are polled detection times, not hardware event times."""
    _check_abort()
    events, dropped = _core.kb_queue_get_events()
    events = events.copy()
    events[:, 1] -= 1          # HID usage -> 0-based key index
    return events, dropped


def kb_queue_check():
    """(pressed, first_press, first_release, last_press, last_release), each array[256]."""
    _check_abort()
    pressed, times = _core.kb_queue_check()
    return pressed, times[0], times[1], times[2], times[3]


def kb_queue_status():
    """Polling intervals, overflow and secureInputPID."""
    return _core.kb_queue_status()


def kb_wait(until_release=False, poll_interval=None):
    """Wait for a key press, or with until_release=True for all keys up -> secs."""
    release = _flag(until_release, 'untilRelease')
    interval = 0.005 if poll_interval is None else _number(poll_interval, 'pollInterval must be a positive scalar.',
                                                           lambda v: v > 0)
    while True:
        down, secs, _ = kb_check()
        if down != release:
            return secs
        _time.sleep(interval)


_NAME_OF = {usage - 1: name for usage, name in _core.key_names()}          # 0-based index -> name
_INDEX_OF = {name: index for index, name in _NAME_OF.items()}
# Case-insensitive fallback; where two names differ only in case ('DELETE' and
# 'Delete') the exact spelling decides, and otherwise the lower index wins.
_INDEX_OF_LOWER = {name.lower(): index for index, name in reversed(_NAME_OF.items())}


def kb_name(key):
    """Name -> 0-based key index; index -> name; key_code bool[256] -> list of names."""
    if isinstance(key, str):
        index = _INDEX_OF.get(key, _INDEX_OF_LOWER.get(key.lower()))
        _check(index is not None, "Unknown key name '%s'.", key)
        return index
    if _np.ndim(key) == 0:
        _check(int(key) in _NAME_OF, 'No key has index %s.', key)
        return _NAME_OF[int(key)]
    return [_NAME_OF.get(int(i), f'usage{int(i) + 1}') for i in _np.flatnonzero(key)]


# ----------------------------------------------------------------------------
# Drawing
# ----------------------------------------------------------------------------

_RECT_MESSAGE = 'The rectangle must be [left top right bottom], or 4xN for several.'


def _rect_shapes(kind, what, w, color, rect_, pen_width, angle):
    own = _target(w, what)
    rects = own[None] if rect_ is None else _rects(rect_, _RECT_MESSAGE)
    pen = 1.0 if pen_width is None else _number(pen_width, 'Pen width must be positive.', lambda v: v > 0)
    _shapes(kind, pen, rects, _colors(color, _S['color_range']), turns=_turns(angle, len(rects), what))


def fill_rect(w, color=None, rect=None, pen_width=None, angle=None):
    """fill_rect(w[, color, rect, angle=]); rect is [l t r b] or 4xN, colours one or 3xN/4xN.
    angle turns each rect about its own centre, in degrees clockwise: one, or one
    for each. So for every drawing function; see rotate for more."""
    _rect_shapes(0, 'fill_rect', w, color, rect, pen_width, angle)


def frame_rect(w, color=None, rect=None, pen_width=None, angle=None):
    """frame_rect(w[, color, rect, pen_width, angle])."""
    _rect_shapes(1, 'frame_rect', w, color, rect, pen_width, angle)


def fill_oval(w, color=None, rect=None, pen_width=None, angle=None):
    """fill_oval(w[, color, rect, angle=])."""
    _rect_shapes(2, 'fill_oval', w, color, rect, pen_width, angle)


def _screen_only(value, ok, message):
    """One of Screen's arguments that changes nothing here: None, or ok."""
    if value is not None:
        _number(value, message, ok)


def frame_oval(w, color=None, rect=None, pen_width=None, pen_height=None, pen_style=None, angle=None):
    """frame_oval(w[, color, rect, pen_width, pen_height, pen_style, angle]). pen_height and
    pen_style are Screen's: an oval's pen is round (pen_height equal to pen_width)
    and solid (pen_style 0)."""
    pen = 1.0 if pen_width is None else pen_width
    _screen_only(pen_height, lambda v: v == pen, "frame_oval's pen_height must equal its pen width: an oval's pen is round.")
    _screen_only(pen_style, lambda v: v == 0, "frame_oval's pen_style must be 0, solid.")
    _rect_shapes(3, 'frame_oval', w, color, rect, pen_width, angle)


def _arc_shapes(what, w, color, rect_, start_angle, arc_angle, pen, angle):
    own = _target(w, what)
    rects = own[None] if rect_ is None else _rects(rect_, _RECT_MESSAGE)
    n = len(rects)
    start = _values(start_angle, 'start_angle must be a finite number of degrees, or one per rect.')
    sweep = _values(arc_angle, 'arc_angle must be a finite number of degrees, or one per rect.')
    _check(len(start) and len(sweep), '%s needs a start angle and an arc angle, in degrees.', what)
    extra = _np.zeros((n, 4))
    extra[:, 0] = _each(start, n, 'start angle') * (_math.pi / 180)
    extra[:, 1] = _each(sweep, n, 'arc angle') * (_math.pi / 180)
    args = (_np.full(n, 8.0), _np.full(n, float(pen)), rects, _each(_colors(color, _S['color_range']), n, 'colour'), extra)
    turns = _turns(angle, n, what)
    _core.add_shapes(*args) if turns is None else _core.add_shapes(*args, _np.ascontiguousarray(turns))


def fill_arc(w, color=None, rect=None, start_angle=None, arc_angle=None, angle=None):
    """fill_arc(w, color, rect, start_angle, arc_angle[, angle]) fills a wedge of the ellipse
    in rect, as Screen('FillArc'): angles in degrees, 0 at the top and increasing
    clockwise; arc_angle may be negative. rect may be 4xN, with an angle or one per
    rect. angle turns each about its rect's centre. Drawn on the GPU and antialiased."""
    _arc_shapes('fill_arc', w, color, rect, start_angle, arc_angle, 0.0, angle)


def frame_arc(w, color=None, rect=None, start_angle=None, arc_angle=None, pen_width=None,
              pen_height=None, pen_style=None, angle=None):
    """frame_arc(w, color, rect, start_angle, arc_angle[, pen_width, pen_height, pen_style, angle])
    draws the arc of the ellipse in rect as a band pen_width pixels wide (default 1)
    inside its edge, with no radii, as Screen('FrameArc'). Angles as fill_arc's.
    pen_height (equal to pen_width) and pen_style (0) are Screen's."""
    pen = 1.0 if pen_width is None else _number(pen_width, 'Pen width must be positive.', lambda v: v > 0)
    _screen_only(pen_height, lambda v: v == pen, "frame_arc's pen_height must equal its pen width.")
    _screen_only(pen_style, lambda v: v == 0, "frame_arc's pen_style must be 0, solid.")
    _arc_shapes('frame_arc', w, color, rect, start_angle, arc_angle, pen, angle)


def draw_arc(w, color=None, rect=None, start_angle=None, arc_angle=None, angle=None):
    """draw_arc(w, color, rect, start_angle, arc_angle) draws the arc one pixel wide,
    as Screen('DrawArc'): frame_arc with a pen of 1."""
    _arc_shapes('draw_arc', w, color, rect, start_angle, arc_angle, 1.0, angle)


def _points(xy, message):
    """2xN positions (a 1-D pair is one point) -> (N, 2)."""
    p = _np.asarray(xy)
    _check(p.dtype.kind in 'biuf', message)
    p = p.reshape(-1, 1) if p.ndim <= 1 else p
    _check(p.ndim == 2 and p.shape[0] == 2 and _np.isfinite(p).all(), message)
    return p.T.astype(float)


def _centre(center):
    if center is None:
        return _ZERO2
    c = _values(center, 'The centre offset must be [x y].')
    _check(c.size == 2, 'The centre offset must be [x y].')
    return c


def draw_dots(w, xy, size=None, color=None, center=None, dot_type=None, lenient=None, angle=None):
    """draw_dots(w, xy 2xN[, size, color, center, dot_type, lenient, angle]); dot_type 0 square,
    1-4 round. angle turns the dots (and each square) about center, in degrees
    clockwise. lenient is Screen's (0 or 1) and changes nothing."""
    _target(w, 'draw_dots')
    _screen_only(lenient, lambda v: v in (0, 1), "draw_dots's lenient must be 0 or 1.")
    ctr = _centre(center)
    turn = _turn(angle, 'draw_dots')
    p = _points(xy, 'Dot positions must be 2xN.') + ctr
    n = len(p)
    half = _each(_values(10 if size is None else size, 'Dot size must be scalar or 1xN.', lambda v: (v > 0).all()),
                 n, 'dot size')[:, None] / 2
    kind = 4
    if dot_type is not None:
        kind = 0 if _number(dot_type, 'dot_type must be 0 (square) or 1 to 4 (round).',
                            lambda v: v in (0, 1, 2, 3, 4)) == 0 else 4
    with _Turned(turn, ctr[0], ctr[1]):
        _shapes(kind, 0.0, _np.hstack([p - half, p + half]), _colors(color, _S['color_range']))


def draw_lines(w, xy, width=None, color=None, center=None, smooth=None, lenient=None, angle=None):
    """draw_lines(w, xy 2xN with N even[, width, color, center, smooth, lenient, angle]): endpoint
    pairs. angle turns the lines about center, in degrees clockwise. smooth (0-2) and
    lenient (0 or 1) are Screen's and change nothing: lines are always antialiased."""
    _target(w, 'draw_lines')
    _screen_only(smooth, lambda v: v in (0, 1, 2), "draw_lines's smooth must be 0, 1 or 2.")
    _screen_only(lenient, lambda v: v in (0, 1), "draw_lines's lenient must be 0 or 1.")
    turn = _turn(angle, 'draw_lines')
    message = 'Line endpoints must be 2xN with N even: pairs of points.'
    _check(_np.ndim(xy) == 2, message)
    p = _points(xy, message)
    _check(len(p) % 2 == 0, message)
    n = len(p) // 2
    widths = _each(_values(1 if width is None else width, 'Line width must be scalar or 1xN.', lambda v: (v > 0).all()),
                   n, 'line width')
    ctr = _centre(center)
    with _Turned(turn, ctr[0], ctr[1]):
        _shapes(5, widths, (p + ctr).reshape(n, 4), _colors(color, _S['color_range']))


def draw_gabor(w, color=None, rect=None, sigma=None, freq=None, angle=None, phase=None, rotation=None):
    """draw_gabor(w[, color, rect, sigma, freq, angle, phase, rotation]): sigma as a fraction of
    the rect's half-size, spatial frequency in cycles per pixel, orientation and
    phase in degrees. The orientation (angle, as it has always been here) is the
    frequency vector's angle clockwise from the right, as make_stimulus's: 0 gives
    vertical bars. rotation turns each whole patch, envelope and carrier, about its
    centre, in degrees clockwise: the trailing angle MATLAB's DrawGabor takes."""
    own = _target(w, 'draw_gabor')
    rects = own[None] if rect is None else _rects(rect, _RECT_MESSAGE)
    s = 0.35 if sigma is None else _number(sigma, 'sigma must be positive.', lambda v: v > 0)
    f = 0.0 if freq is None else _number(freq, 'Spatial frequency must be zero or positive, in cycles per pixel.',
                                         lambda v: v >= 0)
    a = 0.0 if angle is None else _number(angle, 'Orientation must be a scalar in degrees.')
    ph = 0.0 if phase is None else _number(phase, 'Phase must be a scalar in degrees.')
    _shapes(6, s, rects, _colors(color, _S['color_range']), _np.array([f, _math.radians(a), _math.radians(ph), 0.0]),
            _turns(rotation, len(rects), 'draw_gabor'))


def get_image(w, rect=None, out=None):
    """image = get_image(w[, rect]): the last flipped frame as a uint8 (H, W, 3) RGB array,
    as uint16 running 0..1023 from bit_depth=10, or as float32 linear Display-P3
    RGB from hdr=True. HDR values can exceed 1.

    The pixels are copied from the frame's own drawable after rendering and
    before presentation. rect is [left, top, right, bottom] in whole pixels;
    omit it for the whole frame. Requires open_window(readback=True). It shows
    what the GPU rendered, not what the display emitted. A full frame is
    width * height * 3 bytes; pass a rect to keep many frames.

    Optional out is a writable C-contiguous numpy array with the exact output
    shape and dtype (uint8, uint16 for 10-bit SDR, float32 for HDR). It is filled and
    returned unchanged, avoiding a new allocation. Do not access it on another
    thread during the call. This still waits for the latest GPU frame; it is
    not an asynchronous capture queue."""
    _open(w, 'get_image')
    _check(_S['readback'], 'GetImage requires a window opened with readback.')
    if rect is None:
        return _core.get_image(None, out)
    r = _np.asarray(rect)
    _check(r.dtype.kind in 'biuf' and r.size == 4,
           'GetImage rect must be [left top right bottom] in whole pixels inside the window.')
    return _core.get_image(tuple(float(v) for v in r.reshape(-1)), out)


def _noise_args(what, rect_, seed, distribution, chroma, mean, spread):
    r = _rects(rect_, f'{what} needs a rect [left top right bottom].')
    _check(len(r) == 1 and (r == _np.fix(r)).all(), '%s needs a rect [left top right bottom].', what)
    _check((r[0, 2:] - r[0, :2] >= 1).all(), '%s needs a rect at least one pixel across.', what)
    s = int(_np.random.randint(0, 16777216)) if seed is None else _number(
        seed, 'Seed must be an integer from 0 to 16777215.', lambda v: v == int(v) and 0 <= v <= 16777215)
    normal = False
    if distribution is not None:
        d = str(distribution).lower()
        _check(d in ('uniform', 'normal'), "Distribution must be 'uniform' or 'normal'.")
        normal = d == 'normal'
    colour = False
    if chroma is not None:
        c = str(chroma).lower()
        _check(c in ('mono', 'colour', 'color'), "Chroma must be 'mono' or 'colour'.")
        colour = c != 'mono'
    cr = _S['color_range']
    m = _np.array([0.5, 0.5, 0.5, 1.0]) if mean is None else _rgba(mean, cr)
    spr = 0.5 if spread is None else _number(spread, 'Spread must be zero or positive.', lambda v: v >= 0) / cr
    return r, int(s), normal, colour, m, spr


def _noise(r, s, normal, colour, m, spr):
    size = r[0, 2:] - r[0, :2]
    return _core.noise_values(round(size[0]), round(size[1]), s, normal, colour, tuple(m[:3]), spr) * _S['color_range']


def noise_values(w, rect, seed=None, distribution=None, chroma=None, mean=None, spread=None):
    """The exact values draw_noise draws, as an (H, W) or (H, W, 3) array in the colour range."""
    _open(w, 'noise_values')
    return _noise(*_noise_args('noise_values', rect, seed, distribution, chroma, mean, spread))


def draw_noise(w, rect, seed=None, distribution=None, chroma=None, mean=None, spread=None, values=False, angle=None):
    """seed = draw_noise(w, rect[, seed, distribution, chroma, mean, spread, angle=]).
    With values=True returns (seed, noise values) as MATLAB's second output does.
    angle turns the field about its centre, in degrees clockwise; its values are the same."""
    _target(w, 'draw_noise')
    args = _noise_args('draw_noise', rect, seed, distribution, chroma, mean, spread)
    r, s, normal, colour, m, spr = args
    _shapes(7, spr, r, m[None], _np.array([s, float(normal), float(colour), 0.0]), _turns(angle, 1, 'draw_noise'))
    return (s, _noise(*args)) if values else s


# ----------------------------------------------------------------------------
# Presentation
# ----------------------------------------------------------------------------

def flip(w, when=None):
    """(vbl, stimulus_onset, flip_return, missed, slipped) = flip(w[, when]).

    The timestamps are predictions: the display reports when the frame was
    shown about a refresh later, and flip_info(w) and diagnostic(w) give it.
    missed is negative when the deadline was met, as in Screen. A GPU failure
    or no drawable raises an error. A frame that was submitted but never shown does
    not: flip returns its projected time, and flip_info(w) reports it.

    With when, flip hands the frame over and returns at once, however far ahead
    when is. A flip without when made before that frame's refresh shows its
    frame at the refresh after it: that flip waits until half a refresh before
    the earlier frame's refresh, so a loop is held there, not run ahead."""
    _check_abort()
    _open(w, 'flip')
    target = 0.0 if when is None else _number(when, "'when' must be zero or a positive GetSecs timestamp.",
                                              lambda v: v >= 0)
    if _S['propixx'] is not None:
        return _propixx_flip(_S['propixx'], target)
    t, missed, slipped, returned = _flip_frame(target)[:4]
    return t, t, returned, missed, slipped


def _flip_frame(target):
    """Flip the frame drawn; keep the counts flip_info reports."""
    t, confirmed, slip, period, queue_ms, call_ms, returned, token = _core.flip(target)
    S = _S
    S['last_queue_ms'], S['last_flip_ms'], S['last_vbl_confirmed'] = queue_ms, call_ms, confirmed
    missed = t - target - period if target > 0 else 0.0
    slipped = slip if _math.isfinite(slip) else 0.0
    S['last_slip_refreshes'] = slipped
    if slipped != 0:
        S['slip_count'] += 1
        S['last_slip_flip'] = S['flip_count']
    S['flip_count'] += 1
    return t, missed, slipped, returned, period, token


def queue_flip(w, when):
    """(token, pending, capacity) = queue_flip(w, when) renders what is drawn now and
    returns at once; the frame is shown at the refresh at or after when, by a
    thread of its own. Queue frames in order of time, as far ahead as capacity
    allows (as many as fit in a gigabyte): the program can then be late by that
    many frames without one being missed. With every store in use queue_flip
    waits. No frame is skipped: a late one is shown at the next refresh.
    Timing is not yet validated."""
    _check_abort()
    _open(w, 'queue_flip')
    _check(_S['propixx'] is None, 'queue_flip is not available in the ProPixx mode; flip each sub-frame.')
    token, pending, capacity = _core.queue_flip(
        _number(when, 'The presentation time must be a positive GetSecs timestamp.', lambda v: v > 0))
    return token, pending, capacity


def queue_results(w, wait=True):
    """frames = queue_results(w[, wait]) waits (unless wait is False) for the frames
    queued since the last call and returns one row per frame: [requested time,
    presented time, status, token]; status 0 shown, 1 dropped, 2 pending, 3 GPU
    error, 4 no drawable, 5 cancelled. The presented time is nan unless shown.
    Each frame is reported once, with its outcome. The wait ends two seconds
    after the last frame's time; a frame still pending then is reported as
    pending, and again by the next call, until ten seconds after its own time."""
    _open(w, 'queue_results')
    _check_abort()
    return _core.queue_results(_flag(wait, 'wait'))


def queue_cancel(w):
    """n = queue_cancel(w) abandons queued frames not yet handed to the display."""
    _open(w, 'queue_cancel')
    return _core.queue_cancel()



# ----------------------------------------------------------------------------
# PROPixx fast modes

_PROPIXX_PROGRAMS = {4: 'QUAD4X', 12: 'QUAD12X'}
_IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
_ZERO4 = _np.zeros((1, 4))


def propixx(w, rate, delay=2, sequencer='auto'):
    """sub_rect, sub_ifi = propixx(w, rate[, delay, sequencer]) turns on a VPixx PROPixx
    fast mode: rate 4 (QUAD4X: 480 Hz, colour) or 12 (QUAD12X: 1440 Hz, grey), from
    the 120 Hz window. propixx(w, 0) turns it off.

    In the mode, every drawing function given w draws into the current sub-frame,
    whose rect is sub_rect (a quarter of the window: 960 x 540 of the projector's
    1920 x 1080), and flip(w) ends the sub-frame. Every rate-th flip packs the
    sub-frames into one frame and flips it. Sub-frame k (from 0) goes to quadrant
    k mod 4 (top left, top right, bottom left, bottom right) and, at rate 12, to
    the red channel for k 0-3, green for 4-7 and blue for 8-11: VPixx's order,
    which the projector shows in sequence. At 12 each sub-frame is shown grey,
    from its one channel, so draw in grey; at 4 sub-frames keep their colour.

    flip(w) returns (vbl, onset, flip_return, missed, slipped) for the sub-frame:
    vbl is the refresh its frame is sent at and onset when the projector shows
    it, vbl + delay refreshes + k sub-frame periods. Only the flip that completes
    a frame waits; the others return at once, with the times predicted, and
    missed and slipped are those of the frame, reported by the flip that
    completes it. flip(w, when) asks for the sub-frame's onset at or after when.
    propixx_times(w) gives every sub-frame's onset, from the display's report of
    its frame once that has come.

    delay is the projector's latency, in refreshes, from the refresh a frame is
    sent at to the start of its first sub-frame: 2 unless given. PsychMetal does
    not measure it; probes/propixx_order_v1.py is how to.

    sequencer: 'auto' (default) checks through VPixx's libdpx (propixx_status) that
    a PROPixx answers, wakes it if it is asleep, puts it in the mode and reads the mode back,
    and puts it back as it was at propixx(w, 0) or close; if any of that cannot be
    done it warns, saying to set the mode in VPixx's software, and carries on.
    True refuses instead, leaving the window whole. False leaves the projector
    alone. propixx_status, propixx_wake and propixx_sleep reach it directly.

    Each sub-frame starts as the background colour. The transform carries over
    from one sub-frame to the next, as across flips; push_matrix and pop_matrix
    pair within a sub-frame. Sub-frames drawn when the mode is turned off are
    not shown. queue_flip, play_timeline and play_movie are refused in the
    mode."""
    _open(w, 'propixx')
    n = int(_number(rate, 'rate must be 0 (off), 4 (480 Hz) or 12 (1440 Hz).', lambda v: v in (0, 4, 12)))
    if n == 0:
        if _S['propixx'] is not None:
            _propixx_off()
        return None
    _check(_S['propixx'] is None, 'The ProPixx mode is on already; propixx(w, 0) turns it off.')
    _check(not _S['hdr'], 'The ProPixx mode needs an SDR window.')
    lag = _number(delay, 'delay must be 0 to 10 refreshes.', lambda v: 0 <= v <= 10)
    _check(isinstance(sequencer, (str, bool)) and sequencer in ('auto', True, False),
           "sequencer must be 'auto', True or False.")
    r = _S['physical_rect']
    width, height = int(r[2] - r[0]), int(r[3] - r[1])
    _check(width % 2 == 0 and height % 2 == 0, 'The ProPixx mode splits the window in four: it needs an even '
           'width and height.')
    if (width, height) != (1920, 1080):
        _warn('PsychMetal:ProPixxSize', f'The window is {width}x{height}; the PROPixx takes 1920x1080.')
    hw, hh = width // 2, height // 2
    handles = []
    try:
        for _ in range(n):
            handles.append(_core.open_offscreen(float(hw), float(hh), tuple(map(float, _S['bg_color']))))
    except BaseException:
        for h in handles:
            try:
                _core.close_texture(h)
            except Exception:
                pass
        raise
    k = _np.arange(n)
    corner = _np.array([[0.0, 0.0], [hw, 0.0], [0.0, hh], [hw, hh]])[k % 4]
    tint = _np.ones((n, 4)) if n == 4 else _np.eye(4)[k // 4]
    tint[:, 3] = 1
    # The window: its transform goes to the sub-frames; it draws only the packed frame.
    if _S['target'] != 0:
        _core.set_target(0)
        _S['target'] = 0
    xf = tuple(_core.transform())
    _core.set_transform(_IDENTITY)
    _core.set_background_color(0.0, 0.0, 0.0, 1.0)
    P = dict(rate=n, handles=handles, handle_array=_np.array(handles, dtype=float),
             src=_np.tile([0.0, 0.0, 1.0, 1.0], (n, 1)), dst=_np.hstack([corner, corner + [hw, hh]]),
             tint=tint, rect=_np.array([0.0, 0.0, hw, hh]), delay=lag, phase=0, when=0.0,
             period=get_flip_interval(w), groups=[], pending={}, restore=None)
    _S['propixx'] = P
    _propixx_begin(P, 0, xf)
    try:
        P['restore'] = _propixx_program(_PROPIXX_PROGRAMS[n], sequencer)
    except BaseException:
        last = _S['propixx_last']
        _propixx_off()                  # the projector could not be set: the window is whole again
        _S['propixx_last'] = last
        raise
    return P['rect'].copy(), P['period'] / n


def propixx_times(w):
    """times = propixx_times(w): one row for each sub-frame flipped in the ProPixx
    mode (the last time it was on, if it is off), in order: [frame, sub_frame,
    onset, status, vbl, token], frame and sub_frame counted from 0. status is the
    display's report of the frame: 0 shown, and vbl is the time it reported; 1
    dropped, so none of its sub-frames was shown; 2 no report yet (or none kept),
    and vbl is the time projected; 3 GPU error, 4 no drawable. onset is vbl +
    delay refreshes + sub_frame refreshes / rate, the refresh measured. Reports
    come about a refresh after a frame, so read this after the trial."""
    _open(w, 'propixx_times')
    P = _S['propixx'] if _S['propixx'] is not None else _S['propixx_last']
    _check(P is not None, 'propixx_times needs the ProPixx mode: propixx(w, 4) or propixx(w, 12).')
    if P is _S['propixx']:
        _propixx_confirm(P, 256)
    n = P['rate']
    g = _np.array(P['groups'], dtype=float).reshape(-1, 5)   # token, projected, period, status, presented
    shown = (g[:, 3] == 0) & _np.isfinite(g[:, 4]) & (g[:, 4] > 0)
    vbl = _np.where(shown, g[:, 4], g[:, 1])
    frame = _np.repeat(_np.arange(len(g), dtype=float), n)
    sub = _np.tile(_np.arange(n, dtype=float), len(g))
    period = _np.repeat(g[:, 2], n)
    onset = _np.repeat(vbl, n) + P['delay'] * period + sub * period / n
    return _np.column_stack([frame, sub, onset, _np.repeat(g[:, 3], n), _np.repeat(vbl, n),
                             _np.repeat(g[:, 0], n)])


def _propixx_begin(P, k, xf):
    """Sub-frame k becomes what the window draws into: filled with the background,
    with the transform xf."""
    h = P['handles'][k]
    _core.set_target(h)
    _S['target'] = h
    P['phase'] = k
    bg, clip_ = _S['bg_color'], _S['clip']
    plain = xf == _IDENTITY
    special = clip_ is not None or _S['blend'] != 'alpha' or bg[3] < 1
    if not plain:
        _core.set_transform(_IDENTITY)
    if special:
        if clip_ is not None:
            _core.set_clip()
        _core.set_blend_mode(2)
    try:
        _core.add_shapes(_ZERO1, _ONE1, P['rect'][None], _np.asarray(bg, dtype=float)[None], _ZERO4)
    finally:
        if special:
            _core.set_blend_mode(_BLEND_MODES.index(_S['blend']))
            if clip_ is not None:
                _core.set_clip(tuple(map(float, clip_)))
        if not plain:
            _core.set_transform(xf)


def _propixx_transform(P):
    """The transform of the sub-frame being drawn."""
    h = P['handles'][P['phase']]
    if _S['target'] != h:
        _core.set_target(h)
        _S['target'] = h
    return tuple(_core.transform())


def _propixx_flip(P, when):
    n, k = P['rate'], P['phase']
    period = P['period']
    lag = P['delay'] * period
    if when > 0:                        # the frame's refresh, for this sub-frame's onset
        P['when'] = max(P['when'], when - lag - k * period / n, 1e-9)
    if k < n - 1:
        _propixx_begin(P, k + 1, _propixx_transform(P))
        aim = P['when'] if P['when'] > 0 else _core.now()
        vbl = _core.next_refresh(aim)
        if not _math.isfinite(vbl):
            vbl = aim
        return vbl, vbl + lag + k * period / n, _core.now(), 0.0, 0.0
    xf = _propixx_transform(P)
    _core.set_target(0)
    _S['target'] = 0
    blend, clip_ = _S['blend'], _S['clip']
    if clip_ is not None:
        _core.set_clip()
    _core.set_blend_mode(1)             # each sub-frame added into its quadrant and channel of black
    try:
        _core.draw_textures(P['handle_array'], P['src'], P['dst'], _np.zeros(n), P['tint'], _np.zeros(n))
    finally:
        _core.set_blend_mode(_BLEND_MODES.index(blend))
        if clip_ is not None:
            _core.set_clip(tuple(map(float, clip_)))
    target, P['when'] = P['when'], 0.0
    t, missed, slipped, returned, period, token = _flip_frame(target)
    if _math.isfinite(period) and period > 0:
        P['period'] = period
    P['pending'][int(token)] = len(P['groups'])
    P['groups'].append([float(token), t, P['period'], 2.0, float('nan')])
    _propixx_confirm(P, 4)
    _propixx_begin(P, 0, xf)
    return t, t + P['delay'] * P['period'] + k * P['period'] / n, returned, missed, slipped


def _propixx_confirm(P, count):
    """Fill in the display's reports of frames not yet reported."""
    if not P['pending']:
        return
    for token, status, presented, _ in _core.recent_frames(count):
        g = P['pending'].get(int(token))
        if g is not None and status != 2:
            P['groups'][g][3:5] = [float(status), float(presented)]
            del P['pending'][int(token)]


def _propixx_off():
    P = _S['propixx']
    _propixx_confirm(P, 256)
    xf = _propixx_transform(P)
    _core.set_target(0)
    _S['target'] = 0
    for h in P['handles']:
        _core.close_texture(h)
    _core.set_transform(xf)
    _core.set_background_color(*map(float, _S['bg_color']))
    _S['propixx'], _S['propixx_last'] = None, P
    if P['restore'] is not None:
        _propixx_program(P['restore'], 'auto')


def propixx_status():
    """status = propixx_status(): what VPixx's libdpx reports about the PROPixx, with
    no window needed. A dict:

      library     libdpx was found and loaded; path: the file it was loaded from
      ready       a VPixx device answered over USB
      propixx     it is a PROPixx projector; controller: a PROPixx controller
      awake       the projector is awake, not in its sleep mode (None if unknown)
      program     the sequencer's program, e.g. 'RGB', 'QUAD4X', 'QUAD12X' (None
                  if unknown)
      message     what went wrong, or ''

    libdpx is VPixx's library, loaded at run time from the first of: the path in
    PSYCHMETAL_LIBDPX; the copy inside an installed pypixxlib; libdpx.dylib in a
    vpixx folder beside the package folder (for development). Opens the
    connection, reads, and closes it. Nothing is changed."""
    return _vpixx_public(_vpixx('status'))


def propixx_wake():
    """status = propixx_wake(): wakes the PROPixx from its sleep mode through
    VPixx's libdpx; returns propixx_status() after. Refused when libdpx or the
    projector cannot be reached, or the projector stays asleep."""
    return _vpixx_public(_vpixx_must(_vpixx('wake'), 'wake'))


def propixx_sleep():
    """status = propixx_sleep(): puts the PROPixx in its sleep mode (dark, LEDs
    off) through VPixx's libdpx; returns propixx_status() after. Refused when
    libdpx or the projector cannot be reached, or the projector stays awake."""
    return _vpixx_public(_vpixx_must(_vpixx('sleep'), 'sleep'))


def _libdpx_candidates():
    """Where libdpx may be, in order, after PSYCHMETAL_LIBDPX (which the engine
    tries first): inside an installed pypixxlib, which loads the same file itself,
    so the two share one copy; then the development folder beside the package."""
    found = []
    try:
        import importlib.util
        spec = importlib.util.find_spec('pypixxlib')            # found, not imported
        for root in (spec.submodule_search_locations or []) if spec else []:
            found.append(_os.path.join(root, 'lib', 'mac', 'libdpx.dylib'))
    except (ImportError, ValueError):
        pass
    package = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
    found.append(_os.path.join(_os.path.dirname(package), 'vpixx', 'libdpx.dylib'))
    return found


def _vpixx(action, program=''):
    """The PROPixx through VPixx's libdpx, in the engine (PsychMetalVPixx.h):
    action 'status', 'wake', 'sleep' or 'set' (to program, waking the projector if
    it sleeps). Returns the status, with previous (the program before a set) and
    woke. What went wrong is in message; nothing is raised for the device."""
    return _core.vpixx(action, program, _libdpx_candidates())


def _vpixx_public(status):
    return {k: v for k, v in status.items() if k not in ('previous', 'woke')}


def _vpixx_found(status):
    return status['library'] and status['ready'] and (status['propixx'] or status['controller'])


def _vpixx_must(status, what):
    _check(_vpixx_found(status) and not status['message'], f'Could not {what} the PROPixx: {status["message"]}')
    return status


def _propixx_program(program, mode):
    """Put the projector's sequencer in `program` and make sure it is awake. Returns
    the program it was in, to put back, or None when it was left alone. mode True
    refuses when that fails; 'auto' warns and carries on."""
    if mode is False:
        return None
    status = _vpixx('set', program)
    if not (_vpixx_found(status) and not status['message']):
        _check(mode != True, f'Could not put the PROPixx in {program}: {status["message"]}')
        _warn('PsychMetal:ProPixxSequencer', f'The PROPixx was not put in {program}: {status["message"]} '
              f'Set it to {program} in VPixx\'s software, and check that it is awake.')
        return None
    if status.get('woke'):
        print('PsychMetal: the PROPixx was asleep; woke it.')
    print(f'PsychMetal: PROPixx sequencer set to {program}.')
    return status.get('previous') or 'RGB'


def flip_info(w):
    """What became of the last flip, and counts for the session: a dict with
    confirmed, dropped, slipped (refreshes), queueMs, flipMs, flips,
    droppedFrames and slipFlips. confirmed means the display has reported the
    frame shown, dropped that it has reported it never shown. The report comes
    about a refresh after flip returns, and until then both are False; the next flip makes them about the next
    frame. So in a loop that flips every refresh they say nothing, and
    droppedFrames is what to read, when the trial is over: it counts every
    frame of the session reported never shown, queued frames included,
    whenever its report came."""
    _open(w, 'flip_info')
    S = _S
    confirmed, dropped, dropped_frames = _core.flip_status()
    return dict(confirmed=confirmed, dropped=dropped, slipped=S['last_slip_refreshes'],
                queueMs=S['last_queue_ms'], flipMs=S['last_flip_ms'], flips=S['flip_count'],
                droppedFrames=dropped_frames, slipFlips=S['slip_count'])


def grid_anchor(w):
    """(anchor, period, samples) of the measured refresh grid; anchor is NaN before the first confirmed frame."""
    _open(w, 'grid_anchor')
    return _core.grid_anchor()


def next_phase(w, t, phase):
    """The next time at or after t at the given fraction of a refresh past the grid."""
    _open(w, 'next_phase')
    return _core.next_phase(_number(t, 'The time must be a finite GetSecs timestamp.'),
                            _number(phase, 'The phase must be a finite number.'))


def next_refresh(w, t):
    """The next refresh at or after t."""
    _open(w, 'next_refresh')
    return _core.next_refresh(_number(t, 'The time must be a finite GetSecs timestamp.'))


def wait_to_draw(w, target, budget=None):
    """(woke_at, lead, deadline) = wait_to_draw(w, target[, budget=0.004]): sleep until
    drawing must begin for a frame to present at target."""
    _open(w, 'wait_to_draw')
    _check_abort()
    t = _number(target, 'The target presentation time must be a finite GetSecs timestamp.')
    b = 0.004 if budget is None else _number(budget, 'The drawing budget must be a nonnegative number of seconds.',
                                             lambda v: v >= 0)
    return _core.wait_to_draw(t, b)


# ----------------------------------------------------------------------------
# Diagnostics
# ----------------------------------------------------------------------------

def diagnostic(w):
    """Drain pending work and return confirmed history and stage timings (a dict),
    with the same fields as PsychMetal('Diagnostic', w)."""
    _open(w, 'diagnostic')
    h, summary = _core.diagnostic()
    S = _S
    summary.update(presentation=S['presentation'], lastQueueMs=S['last_queue_ms'], lastFlipMs=S['last_flip_ms'], colorRange=S['color_range'],
                   logicalRect=S['logical_rect'], physicalRect=S['physical_rect'],
                   lastVblConfirmed=S['last_vbl_confirmed'],
                   backgroundColor=S['bg_color'], flips=S['flip_count'], slipFlips=S['slip_count'],
                   droppedFrames=int(summary['missingPresentedTimes']), bitDepth=S['bit_depth'], blendFunction=S['blend'],
                   lastSlipFlip=S['last_slip_flip'], lastSlipRefreshes=S['last_slip_refreshes'])
    ifi = S['ifi']
    status = h[:, 3]
    actual = h[:, 2].copy()
    actual[status != 0] = _np.nan
    projected = h[:, 1]
    lead = (projected - h[:, 4]) / ifi
    lead = lead[_np.isfinite(lead)]
    summary['projectionLeadRefreshes'] = float(_np.median(lead)) if lead.size else float('nan')
    # Fit the refresh period on the longest run of consecutive confirmed frames.
    fit = _np.zeros(len(actual), dtype=bool)
    candidate = _np.flatnonzero((status == 0) & _np.isfinite(actual))
    if candidate.size:
        gaps = _np.diff(actual[candidate])
        new_run = _np.concatenate([[True], (_np.diff(candidate) != 1) | (gaps < 0.5 * ifi) | (gaps > 1.5 * ifi)])
        run_number = _np.cumsum(new_run)
        longest = _np.argmax(_np.bincount(run_number)[1:]) + 1
        fit[candidate[run_number == longest]] = True
    tick, when = h[fit, 0], actual[fit]
    if tick.size >= 2 and tick.max() > tick.min():
        ct, cw = tick - tick.mean(), when - when.mean()
        measured = float(_np.sum(ct * cw) / _np.sum(ct ** 2))
        resid = cw - measured * ct
        summary.update(measuredRefreshIFI=measured, measuredRefreshHz=1 / measured, measuredRefreshSamples=int(tick.size),
                       refreshFitRmsUs=float(_np.sqrt(_np.mean(resid ** 2)) * 1e6),
                       refreshFitMaxAbsUs=float(_np.max(_np.abs(resid)) * 1e6))
    else:
        summary.update(measuredRefreshIFI=float('nan'), measuredRefreshHz=float('nan'),
                       measuredRefreshSamples=int(tick.size), refreshFitRmsUs=float('nan'),
                       refreshFitMaxAbsUs=float('nan'))
    frame_id = _np.round((projected - projected[0]) / ifi) if len(projected) else _np.zeros(0)
    gpu_ms = _np.full(len(h), _np.nan)
    valid = (h[:, 8] > 0) & (h[:, 9] >= h[:, 8])
    gpu_ms[valid] = (h[valid, 9] - h[valid, 8]) * 1000
    sh = S['startup_history']
    summary['startupAttempts'] = int(sh.shape[0])
    summary['startupSeconds'] = S['startup_seconds']
    return dict(
        flipNumber=h[:, 0], frameID=frame_id, projectedTimestamp=projected, actualTimestamp=actual,
        actualStatus=status, targetErrorMs=(actual - projected) * 1000, scheduledAt=h[:, 4],
        projectionLeadMs=(projected - h[:, 4]) * 1000, confirmationCallbackTime=h[:, 5],
        confirmationDelayMs=(h[:, 5] - actual) * 1000, commandStatus=h[:, 6], requestedTime=h[:, 7],
        scheduledAfterWhenMs=(projected - h[:, 7]) * 1000, presentRequestedTime=h[:, 10],
        # measuredLeadMs is stamped when Flip starts, before nextDrawable, so it
        # includes drawable-pool backpressure; pipelineLeadMs is stamped at commit.
        measuredLeadMs=(actual - h[:, 4]) * 1000, committedTime=h[:, 11],
        pipelineLeadMs=(actual - h[:, 11]) * 1000, drawableWaitMs=h[:, 12], encodeMs=h[:, 13],
        presentErrorMs=(actual - h[:, 10]) * 1000, gpuPassMs=gpu_ms,
        gpuStartTime=h[:, 8], gpuEndTime=h[:, 9], summary=summary,
        startup=dict(token=sh[:, 0], status=sh[:, 1], presentedTime=sh[:, 2], callbackTime=sh[:, 3],
                     gpuDone=sh[:, 4], committedTime=sh[:, 5], seconds=S['startup_seconds']))


def frame_stats(d, ifi, discard=0):
    """Presentation statistics from a diagnostic() history, as PsychMetalFrameStats.

    frame_stats(d, ifi) uses every row; frame_stats(d, ifi, 120) discards the
    first 120. Intervals are taken only between ADJACENT confirmed rows, and the
    rate comes from the MEAN interval, not the median, which would hide dropped
    frames. Returns a dict: frames, confirmed, unconfirmed, achievedHz,
    medianIntervalMs, p99IntervalMs, minIntervalMs, maxIntervalMs, spreadMs,
    onePerRefresh, skipped, gaps, leadMedianMs, leadRefreshes, pipelineLeadMs,
    pipelineRefreshes, drawableWaitMs."""
    _check(isinstance(d, dict) and 'actualStatus' in d and 'actualTimestamp' in d,
           'The first argument must be a PsychMetal Diagnostic history.')
    _check(not isinstance(ifi, (bool, _np.bool_)), 'ifi must be a positive scalar.')
    if discard is None:
        discard = 0
    _check(not isinstance(discard, (bool, _np.bool_)), 'discard must be a nonnegative integer.')
    ifi = _number(ifi, 'ifi must be a positive scalar.', lambda v: v > 0)
    discard = _number(discard, 'discard must be a nonnegative integer.',
                      lambda v: v >= 0 and v == int(v))
    status = _np.asarray(d['actualStatus'], dtype=float).reshape(-1)
    actual = _np.asarray(d['actualTimestamp'], dtype=float).reshape(-1)
    _check(status.size == actual.size, 'Timestamp/status lengths differ.')
    total = status.size
    for key in ('measuredLeadMs', 'pipelineLeadMs', 'drawableWaitMs'):
        if key in d:
            _check(_np.asarray(d[key]).size == total, key + ' length must match the presentation history.')
    _check('pipelineLeadMs' not in d or 'drawableWaitMs' in d, 'Pipeline history requires drawableWaitMs.')
    start = min(int(discard), total)
    status, actual = status[start:], actual[start:]
    ok = (status == 0) & _np.isfinite(actual) & (actual > 0)
    adj = _np.flatnonzero(ok[:-1] & ok[1:])
    iv = (actual[adj + 1] - actual[adj]) * 1000
    refresh_gaps = iv / (ifi * 1000)
    # MATLAB rounds half-refresh ties away from zero; NumPy's round uses ties-to-even.
    gaps = _np.copysign(_np.floor(_np.abs(refresh_gaps) + .5), refresh_gaps)
    nan = float('nan')

    def picked(key):
        if key not in d or not ok.any():
            return _NONE
        v = _np.asarray(d[key], dtype=float).reshape(-1)
        _check(v.size == total, key + ' length must match the presentation history.')
        v = v[start:][ok]
        return v[_np.isfinite(v)]

    def med(v):
        return float(_np.median(v)) if v.size else nan

    p99 = float(_np.percentile(iv, 99)) if iv.size else nan
    lead, pipe, dwait = picked('measuredLeadMs'), picked('pipelineLeadMs'), picked('drawableWaitMs')
    return dict(frames=int(status.size), confirmed=int(ok.sum()), unconfirmed=int((~ok).sum()),
                achievedHz=1000 / float(_np.mean(iv)) if iv.size and _np.mean(iv) > 0 else nan,
                medianIntervalMs=med(iv), p99IntervalMs=p99,
                minIntervalMs=float(iv.min()) if iv.size else nan, maxIntervalMs=float(iv.max()) if iv.size else nan,
                spreadMs=p99 - med(iv), onePerRefresh=int(_np.sum(gaps == 1)), skipped=int(_np.sum(gaps > 1)),
                gaps=gaps, leadMedianMs=med(lead), leadRefreshes=med(lead) / (ifi * 1000),
                pipelineLeadMs=med(pipe), pipelineRefreshes=med(pipe) / (ifi * 1000), drawableWaitMs=med(dwait))


# ----------------------------------------------------------------------------
# Running
# ----------------------------------------------------------------------------

def run(fn, *args, threaded=False, **kwargs):
    """Run fn(*args, **kwargs) and return its result.

    threaded=False: fn runs on the main thread, as under Octave's command line.
    threaded=True: fn runs on a worker thread while the main thread services
    AppKit, as under MATLAB. Ctrl-C then makes the next flip, get_mouse or
    kb_check raise KeyboardInterrupt in fn, so its cleanup (close) runs."""
    if not threaded:
        _clear_stop()
        return fn(*args, **kwargs)
    _check(_core.on_main_thread(), 'run(..., threaded=True) must be called from the main thread.')
    result, error = [None], [None]

    def worker():
        try:
            result[0] = fn(*args, **kwargs)
        except BaseException as e:   # re-raised on the main thread below
            error[0] = e

    _clear_stop()
    thread = _threading.Thread(target=worker, name='psychmetal-caller')
    thread.start()
    while thread.is_alive():
        try:
            _core.service_main_run_loop(0.05)
        except KeyboardInterrupt:
            stop()
    thread.join()
    _clear_stop()
    if error[0] is not None:
        raise error[0]
    return result[0]


_started = None     # the thread start() last made


def start(fn, *args, done=None, **kwargs):
    """thread = start(fn, *args, **kwargs) runs fn on a thread of its own and returns
    at once. It is for a program whose main thread must go on running a loop of
    its own: an app on an iPhone, where the main thread belongs to the app, or a
    Mac program with its own window toolkit. When fn ends, done(result, error) is
    called on that thread; error is what fn raised, or None. A window fn left
    open is closed first. stop() ends fn at its next frame.

    While fn runs, the main thread must stay free and must leave psychmetal to
    fn: do not wait for the thread there. A psychmetal call made there waits at
    most 50 ms for fn's current call, then raises. One experiment runs at a time."""
    global _started
    _check(_started is None or not _started.is_alive(),
           'An experiment is already running: wait for it to end.')

    def worker():
        result = error = None
        before = _S
        try:
            result = fn(*args, **kwargs)
        except BaseException as e:      # handed to done, which decides what it is worth
            error = e
        if _S is not None and _S is not before:
            try:
                close(_S['buffer'])
            except Exception as e:
                error = error or e
        if done is not None:
            done(result, error)

    _clear_stop()
    _started = _threading.Thread(target=worker, name='psychmetal-caller', daemon=True)
    _started.start()
    return _started


def stop():
    """Make the experiment's next flip, get_mouse, mouse_events, touch_events,
    kb_check, kb_queue_check, kb_queue_get_events, queue_results, wait_to_draw or
    audio_results raise KeyboardInterrupt, and end a wait_secs or an
    audio_results wait early, from any thread: what Ctrl-C does under
    run(..., threaded=True). The experiment's own cleanup then closes the window.
    A play_timeline that is running ends at its next frame, and one about to
    start ends at once. The next start or run clears it."""
    _abort.set()
    _core.cancel_timeline()


def _clear_stop():
    _abort.clear()
    _core.cancel_timeline(False)


# Reusable CPU descriptions, not full-frame arrays; each draw sends 15 numbers.
def _options(options):
    """Named options as the engine takes them: text, or a flat list of numbers."""
    out = {}
    for name, value in options.items():
        if isinstance(value, str):
            out[name] = value
        else:
            a = _np.asarray(value)
            _check(a.dtype.kind in 'biuf', f'Invalid option: {name} must be real numbers or text.')
            out[name] = a.astype(float).reshape(-1).tolist()
    return out


def _stimulus_parameters(base, options):
    return _np.array(_core.stimulus_with(_np.asarray(base, dtype=float), _options(options)))


def make_stimulus(kind, **options):
    """Reusable GPU noise/grating recipe; no window or image allocation needed.

    kind: 'grating' or 'noise'. Options: mean (scalar/RGB, 0..1), contrast
    (0..1), frequency (cycles/pixel), orientation and phase (degrees), seed,
    grain (noise-cell pixels), colour, normal, opacity, aperture ('rect',
    'ellipse', 'gaussian'), sigma (fraction of aperture half-width/height).
    Grating direction is its frequency-vector direction, clockwise from +x.
    Recipe values use 0..1 independently of color_range. See GPU-STIMULI.md.
    """
    _check(isinstance(kind, str), 'kind must be grating or noise.')
    return _core.make_stimulus(kind, _options(options))   # a tuple: immutable, independent of any session


def _mask_parameters(recipe):
    _check(isinstance(recipe,tuple) and len(recipe)==8, 'Use make_mask to create a mask recipe.')
    a=_np.asarray(recipe)
    _check(a.dtype.kind in 'biuf' and a.shape==(8,), 'Invalid mask description.')
    a=_np.asarray(a,dtype=float)
    _core.check_mask(a)
    return a


def make_mask(kind, **options):
    """Immutable GPU coverage recipe; no texture/window/allocation on GPU required.

    ellipse, gaussian, annulus, raised_cosine. center is x/y in normalized
    half-aperture units; radius, inner, edge and sigma use those units too.
    The edge is an inward raised-cosine fade. Zero is exactly hard: each pixel
    is wholly in or out by where its centre is, so images that meet at the edge
    are never mixed.
    Coverage scales independently of carrier sampling. See GPU-MASKS.md.
    """
    _check(isinstance(kind, str), 'Unknown mask kind; it is ellipse, gaussian, annulus or raised_cosine.')
    return _core.make_mask(kind, _options(options))


def draw_stimulus(w, stimulus, dst_rect=None, mask=None, coverage=None, angle=None, **overrides):
    """Draw a reusable recipe, optionally overriding parameters for this draw.

    mask is an analytic make_mask recipe or a MakeTexture one-channel coverage
    handle (0 transparent, 1 opaque). coverage accepts an additional analytic
    recipe when mask is an image handle. All coverage factors multiply the
    procedural aperture and opacity. Coverage scales to dst_rect;
    carrier frequency and noise grain remain in display pixels. Parameters
    and the current mask texture version are captured at draw time. angle turns
    the whole stimulus, aperture and pattern, about its centre, in degrees clockwise.
    """
    _check_abort()
    _check(isinstance(stimulus, tuple) and len(stimulus) == 15, 'Use make_stimulus to create a recipe.')
    turn = _turn(angle, 'draw_stimulus')
    p = _stimulus_parameters(stimulus, overrides)
    # Validate before changing targets; native code revalidates at its boundary.
    _check(_S is not None and _is_window(w), 'draw_stimulus requires a window.')
    rect = _np.asarray(_window_rect(w) if dst_rect is None else dst_rect, dtype=float)
    _check(rect.size == 4 and _np.isfinite(rect).all(), 'Destination must be four finite coordinates.')
    rect = _np.ascontiguousarray(rect.reshape(4))
    _check(rect[2] > rect[0] and rect[3] > rect[1], 'Destination must have positive size.')
    if isinstance(mask,tuple):
        _check(coverage is None, 'Supply an analytic mask only once.')
        coverage,mask=mask,None
    c=None if coverage is None else _mask_parameters(coverage)
    m = 0 if mask is None else _texture(mask)
    _target(w, 'draw_stimulus')
    with _Turned(turn, (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2):
        if c is None: _core.draw_stimulus(p, rect, m)
        else: _core.draw_stimulus(p, rect, m, c)


def create_shader(w, source):
    """Compile a custom psychmetal_main fragment function before a trial.

    Fixed ABI, normalized straight RGBA output and sixteen scalar parameters.
    See CUSTOM-SHADERS.md. Compilation errors include Metal diagnostics.
    """
    _open(w,'create_shader')
    _check(isinstance(source,str) and source and '\0' not in source and len(source.encode('utf-8'))<=262144,'Shader source must be nonempty UTF-8 without NUL, at most 256 KiB.')
    handle=_core.create_shader(source);_S['shaders'].add(handle);return handle


def close_shader(w, shader):
    """Expire a shader handle; queued frames and native timelines retain it."""
    _open(w,'close_shader')
    h=_number(shader,'Invalid shader handle.')
    _core.close_shader(h)
    _S['shaders'].discard(h)


def draw_shader(w, shader, parameters=None, dst_rect=None, mask=None, coverage=None, angle=None):
    """Queue a custom shader, copying up to sixteen finite scalar parameters.

    Parameters are raw normalized shader values, independent of ColorRange.
    Optional analytic/image coverage follows draw_stimulus. No compilation
    or GPU allocation occurs here; use create_shader outside the trial. angle
    turns the destination about its centre, in degrees clockwise.
    """
    _check_abort()
    turn = _turn(angle, 'draw_shader')
    _check(_S is not None and _is_window(w),'draw_shader requires a window.')
    h=_number(shader,'Invalid shader handle.',lambda v:v in _S['shaders'])
    values=_np.array([],dtype=float) if parameters is None else _values(parameters,'Shader parameters must be finite scalar values.')
    _check(values.size<=16 and (abs(values)<=1e6).all(),'At most sixteen parameters bounded to +/-1000000.')
    p=_np.zeros(16);p[:values.size]=values
    dst=_np.asarray(_window_rect(w) if dst_rect is None else dst_rect,dtype=float).reshape(-1)
    _check(dst.size==4 and _np.isfinite(dst).all() and (abs(dst)<=1e6).all() and dst[2]>dst[0] and dst[3]>dst[1],'Invalid shader destination.')
    if isinstance(mask,tuple):
        _check(coverage is None,'Supply an analytic mask only once.');coverage,mask=mask,None
    c=None if coverage is None else _mask_parameters(coverage)
    m=0 if mask is None else _texture(mask)
    _target(w,'draw_shader')
    with _Turned(turn,(dst[0]+dst[2])/2,(dst[1]+dst[3])/2):
        if c is None:_core.draw_shader(h,p,dst,m)
        else:_core.draw_shader(h,p,dst,m,c)


def update_timeline(updates):
    """Update a running native timeline: N x 3 [draw index, parameter, value].

    Zero-based draw indices. Parameters: contrast0, phase degrees1, x/y offset2/3.
    Values override tracks until playback ends; each batch is atomic. Call from
    a second thread while play_timeline runs. No scene/resource changes allowed.
    """
    p=_np.asarray(updates)
    _check(p.dtype.kind in 'biuf' and p.ndim==2 and p.shape[1]==3,'Timeline updates must be N x 3 real values.')
    _core.update_timeline(_np.asarray(p,dtype=float))


def recent_frames(w, count=32):
    """Bounded, non-draining snapshot: rows [token, status, presented, committed].

    Status 0 is confirmed, 1 dropped, 2 pending, 3 GPU error, 4 no drawable.
    Pending rows may be updated on later calls. Only status 0 with a positive
    presented timestamp measures presentation; committed is not presentation.
    """
    _open(w, 'recent_frames')
    if isinstance(count, bool) or not isinstance(count, (int, _np.integer)) or not 1 <= count <= 256:
        _fail('count must be an integer from 1 to 256.')
    return _core.recent_frames(int(count))


def environment_report(w=None):
    """Engine, OS, GPU and Python versions; optional window diagnostics (may wait)."""
    from .environment import collect
    return collect(__import__(__name__, fromlist=['']), w)


def export_environment_report(path, w=None):
    """Save an environment report as a new JSON file. Does not overwrite files."""
    from .environment import export
    return export(environment_report(w), path)


def play_timeline(w, frames, tracks=None, keyframes=None):
    """Replay the queued scene natively, blocking without per-frame host calls.

    tracks: N x 6 [zero-based draw index, parameter, kind, even period, amplitude,
    offset]. Parameters 0 contrast, 1 phase degrees, 2/3 x/y pixel translation;
    kinds 0 cosine, 1 periodic ramp. Only procedural draws can be animated.
    keyframes: N x 4 [draw index, parameter, zero-based frame, value], linearly
    interpolated with endpoint values held outside the supplied frame range.
    All queued drawing commands (including text/shapes) count toward draw indices.
    Escape/three fingers or stop() ends playback. While it plays, another thread
    can read input (get_mouse, mouse_events, touch_events, kb_check, the keyboard
    queue), wait (wait_secs) and call update_timeline; other calls wait for it.

    The result says what the display reported: shown samples, late ones (shown
    more than half a refresh late; firstLateSample is the first, zero-based) and
    the refreshes they cost, and meanSampleMs, how long a sample actually stayed
    on screen, from which the stimulus's actual frequency follows. See TIMELINE.md.
    """
    _check_abort()
    _open(w, 'play_timeline')
    _check(_S['propixx'] is None, 'play_timeline is not available in the ProPixx mode.')
    n=_number(frames, 'Timeline frames must be integers from 1 to 1000000.',
              lambda v: 1 <= v <= 1000000 and v == int(v))
    a=_np.empty((0,6)) if tracks is None else _np.asarray(tracks)
    _check(a.dtype.kind in 'biuf' and a.ndim == 2 and a.shape[1] == 6,
           'Timeline tracks must be N x 6 real numbers.')
    keys=_np.empty((0,4)) if keyframes is None else _np.asarray(keyframes)
    _check(keys.dtype.kind in 'biuf' and keys.ndim == 2 and keys.shape[1] == 4,
           'Timeline keyframes must be N x 4 real numbers.')
    result=_core.play_timeline(n, _np.asarray(a,dtype=float), _np.asarray(keys,dtype=float))
    S=_S
    if result['submitted']:
        S['last_queue_ms'],S['last_flip_ms']=result['lastQueueMs'],result['lastFlipMs']
        S['last_vbl_confirmed']=result['lastConfirmed']
        S['flip_count']+=result['submitted']
    _check_abort()
    return result

# ---- movies (MOVIES.md) ---------------------------------------------------------

_SOUND_MODES = ('auto', 'off', 'resample', 'stretch')


def _movie(movie):
    m = _S['movies'].get(_real(movie)) if _S is not None else None
    if m is None:
        _fail('Unknown or closed movie handle.')
    return m


def open_movie(w, path):
    """movie, info = open_movie(w, path)

    Opens a movie file for drawing its frames: any file AVFoundation reads (.mov,
    .mp4, .m4v; H.264, HEVC, ProRes and the others the system decodes). The
    frame times are read now, without decoding. info: width and height as shown
    (turned as the file asks), frames, frameRate, duration (seconds),
    constantRate, soundChannels and soundRate (0 without sound), codec (four
    characters, e.g. 'avc1', 'hvc1', 'apcn'). Frames are numbered from 0."""
    _open(w, 'open_movie')
    import os
    _check(isinstance(path, (str, os.PathLike)), 'The movie path must be a string.')
    handle, info = _core.open_movie(os.fspath(path))
    _S['movies'][handle] = dict(info=info, sounds={})
    return handle, dict(info)


def transcode_movie(source, destination, codec='h264'):
    """Re-encode every frame as a keyframe, without opening a display window.

    Preserves video sample timestamps and orientation. Audio becomes stereo PCM
    in .mov or AAC in .mp4/.m4v. h264, hevc, prores422, prores4444 are supported
    where the device can encode them; ProRes requires .mov. Returns frame count.
    The previous destination survives any failed conversion.
    """
    import os
    _check(isinstance(codec,str) and codec in _CODECS, 'Unsupported conversion codec.')
    return _core.transcode_movie(os.fspath(source), os.fspath(destination), codec)


def prepare_movie(w, movie, frames=8, max_bytes=256*1024*1024):
    """Decode a lookahead ring before playback. frames=0 preloads the whole movie.

    max_bytes bounds decoded BGRA pixels; raises before decoding if they do not fit.
    Preloaded frames permit instant random access. Open movies default to an
    eight-frame lookahead, reduced for large frames to fit 256 MiB.
    """
    _open(w, 'prepare_movie')
    _movie(movie)
    f=int(_number(frames, 'frames must be a whole number 0..256.', lambda x: 0<=x<=256 and x==int(x)))
    b=int(_number(max_bytes, 'max_bytes must be a whole number 16..2147483648.', lambda x: 16<=x<=2147483648 and x==int(x)))
    return _core.prepare_movie(int(_real(movie)),f,b)


def movie_frame_times(movie):
    """Each frame's presentation time in the movie, seconds, from the file."""
    _movie(movie)
    return _core.movie_frame_times(int(_real(movie))).reshape(-1)


def _movie_rects(w, info, src_rect, dst_rect, target_rect):
    size = _np.array([info['width'], info['height']] * 2, dtype=float)
    src = _np.array([0, 0, info['width'], info['height']], dtype=float) if _is_empty(src_rect) else \
        _rects(src_rect, 'src_rect must be [left top right bottom] in the frame\'s pixels.', order=False).reshape(-1)
    _check(src.size == 4 and (src >= 0).all() and (src <= size).all() and src[2] > src[0] and src[3] > src[1],
           'src_rect must lie inside the frame and have positive size.')
    if _is_empty(dst_rect):            # native size, centred in what is drawn into
        pr = target_rect
        centre = _np.array([(pr[0] + pr[2]) / 2, (pr[1] + pr[3]) / 2])
        half = (src[2:] - src[:2]) / 2
        dst = _np.r_[centre - half, centre + half]
    else:
        dst = _rects(dst_rect, 'dst_rect must be one [left top right bottom] in window pixels.').reshape(-1)
        _check(dst.size == 4, 'dst_rect must be one [left top right bottom] in window pixels.')
    return src / size, dst


def draw_movie_frame(w, movie, index, src_rect=None, dst_rect=None, angle=0, filter_mode=1,
                     global_alpha=None, modulate_color=None):
    """draw_movie_frame(w, movie, index[, src_rect, dst_rect, angle, filter_mode, global_alpha, modulate_color])

    Draws frame `index` (from 0) into this frame, as draw_texture draws a
    texture, so a movie can be part of any stimulus. Drawing the frame after the
    last one drawn continues decoding; any other frame is decoded from the
    nearest frame before it that can be decoded alone (every frame, in ProRes)."""
    m = _movie(movie)
    target_rect = _target(w, 'draw_movie_frame')
    i = _number(index, 'The frame index must be a whole number from 0.', lambda v: v >= 0 and v == int(v))
    src, dst = _movie_rects(w, m['info'], src_rect, dst_rect, target_rect)
    a = _number(angle, 'Angle must be finite and bounded.', lambda v: abs(v) <= 1e6)
    f = _number(filter_mode, _FILTER_MESSAGE, lambda v: v in (0, 1))
    tint = _colors(modulate_color, _S['color_range']).reshape(-1).copy()
    _check(tint.size == 4, 'Supply one tint colour.')
    if global_alpha is not None:
        tint[3] *= _number(global_alpha, 'Alpha must be inside ColorRange.',
                           lambda v: 0 <= v <= _S['color_range']) / _S['color_range']
    _core.draw_movie_frame(int(_real(movie)), int(i), src, dst, a, _np.clip(tint, 0, 1), int(f))


def refreshes_per_frame(refresh_hz, frame_rate):
    """The whole number of refreshes each movie frame is shown for: refresh_hz /
    frame_rate rounded to the nearest, a half rounded up, and at least 1.
    Every frame is shown for the same number; the movie then plays at
    refresh_hz / that, which play_movie reports as rate."""
    _check(refresh_hz > 0 and frame_rate > 0, 'Rates must be positive.')
    return max(1, int(_math.floor(refresh_hz / frame_rate + 0.5)))


def play_movie(w, movie, first=0, count=None, refreshes=None, src_rect=None, dst_rect=None, when=None,
               sound='auto', gain=1):
    """report = play_movie(w, movie[, first, count, refreshes, src_rect, dst_rect, when, sound, gain])

    Shows frames first .. first+count-1 (all, by default), each for the same
    whole number of refreshes: `refreshes`, or by default the nearest whole
    number to the refresh rate over the movie's frame rate (refreshes_per_frame).
    No frame is skipped, repeated more than the others, or altered; a frame the
    display shows late is reported, not dropped. The first frame is shown at the
    refresh at or after `when` (GetSecs; default: as soon as it is decoded).
    Escape, three fingers or stop() end it early.

    sound (the movie's sound, through PsychMetal audio; audio must be open):
      'auto'     played when the frames play at the movie's own rate (within
                 0.2 %); otherwise not, with a warning. The default.
      'off'      not played.
      'resample' played faster or slower with the frames, so it stays with them,
                 its pitch moved by the same ratio.
      'stretch'  played over the same time as the frames at its own pitch
                 (AVFoundation's spectral time-pitch algorithm).
    The sound's first sample is scheduled for the refresh of the first frame.

    report: frames (shown), submitted (refreshes), shown and late (refreshes
    the display reported, and those shown more than half a refresh late),
    lateRefreshes, start (the refresh the first frame was aimed at),
    firstPresented, longestIntervalMs, refreshes, rate (movie frames per second
    as played), sound (the mode used), voice, cancelled."""
    _check_abort()
    _open(w, 'play_movie')
    _check(_S['propixx'] is None, 'play_movie is not available in the ProPixx mode; draw_movie_frame and flip each sub-frame.')
    m = _movie(movie)
    info = m['info']
    total = int(info['frames'])
    f0 = int(_number(first, 'first must be a whole frame number from 0.', lambda v: v >= 0 and v == int(v)))
    n = total - f0 if count is None else int(_number(count, 'count must be a whole number of frames, at least 1.',
                                                      lambda v: v >= 1 and v == int(v)))
    _check(f0 + n <= total and n >= 1, 'The frames to play lie outside the movie (%d frames, from 0).', total)
    hz = 1 / get_flip_interval(w)
    k = refreshes_per_frame(hz, info['frameRate']) if refreshes is None else int(_number(
        refreshes, 'refreshes must be a whole number from 1 to 1000.', lambda v: 1 <= v <= 1000 and v == int(v)))
    rate = hz / k
    _check(sound in _SOUND_MODES, "sound must be 'auto', 'off', 'resample' or 'stretch'.")
    g = _number(gain, 'gain must be 0 to 1000.', lambda v: 0 <= v <= 1000)
    src, dst = _movie_rects(w, info, src_rect, dst_rect, _window_rect(w))
    mode, handle = 'off', 0
    if sound != 'off' and info['soundChannels'] > 0:
        status = _core.audio_status()
        speed = rate / info['frameRate']
        matched = abs(speed - 1) <= 0.002
        if not status['open']:
            if sound != 'auto':
                _fail('Audio is not open: open_audio() first, or play the movie with sound=\'off\'.')
        elif sound == 'auto' and not matched:
            _warn('PsychMetal:MovieSound',
                  f"The movie's frames play at {rate:.4g} per second, not its {info['frameRate']:.4g}, so its sound "
                  "is not played. sound='resample' or 'stretch' plays it with them.")
        else:
            mode = 'auto' if sound == 'auto' else sound
            s = 1.0 if mode == 'auto' else speed
            key = (status['info']['rate'], round(s, 9), mode == 'stretch', f0, n)
            handle = m['sounds'].get(key, 0)
            if not handle:
                # Keep one cached track per movie; arbitrary subranges must
                # not accumulate entire decoded soundtracks in memory.
                for old in m['sounds'].values():
                    _core.close_sound(old)
                m['sounds'].clear()
                samples = _core.movie_sound(int(_real(movie)), key[0], s, int(key[2]))
                if f0 or n != total:
                    times = movie_frame_times(movie)
                    begin = int(_math.floor(max(0., (times[f0]-times[0])*key[0]/s)+.5))
                    length = int(_math.floor(n/rate*key[0]+.5))
                    samples = samples[begin:begin+length]
                if len(samples):
                    handle = _core.make_sound(samples, None)
                    m['sounds'][key] = handle
                else:
                    mode = 'off'
    t = None if when is None else _number(when, 'when must be a finite GetSecs time, or None.')
    result = _core.play_movie(int(_real(movie)), f0, n, k, src, dst, t, handle, g)
    S = _S
    if result['submitted']:
        S['flip_count'] += result['submitted']
    result.update(refreshes=k, rate=rate, sound=mode)
    _check_abort()
    return result


_CODECS = ('prores4444', 'prores422', 'hevc', 'h264')


def start_movie_recording(w, path, codec='prores4444', scale=1, sound=True, clock='live'):
    """start_movie_recording(w, path, codec='prores4444', scale=1, sound=True, clock='live')

    Records every frame the window presents from now on (flip, queue_flip,
    play_timeline, play_movie) to a movie file, until stop_movie_recording or
    close. Each frame is written once, stamped with the refresh it was aimed at,
    counted from the first recorded frame, so a frame shown for several refreshes
    lasts that long in the movie. No frame is dropped: if the encoder falls
    behind, flip waits for it, so a live program may run slower while recording.

    codec: 'prores4444' (default; visually lossless, large), 'prores422',
    'hevc' or 'h264'. path ends in .mov (any codec), or .mp4 or .m4v (hevc,
    h264); an existing file is replaced. scale: 0.05 to 1 of the window's size,
    scaled on the GPU.

    sound: when audio is open (open_audio), everything it plays from now on is
    the movie's sound track, the output's first two channels, placed by the times
    it is heard, so a sound scheduled for a frame's time is on that frame in the
    movie. Linear PCM in .mov; AAC in .mp4 and .m4v. Audio opened after this is
    not recorded.

    clock='virtual': Flip and queued/native playback use logical refresh times;
    time inside Flip is excluded from get_secs. wait_secs counts real waits.
    New sound commands render on that logical timeline using the same mixer;
    stop existing voices and open audio before recording. QueueFlip needs direct
    presentation and increasing logical targets. Native playback excludes decode
    and scene-sampling work; QueueResults waits do not stretch the export.
    Frame-keyed Play resolves tokens from this recording: issue it immediately
    after QueueFlip, before later frames. Retroactive PCM edits fail the export.
    Device diagnostics/input/audio events stay physical.
    The clock returns to physical time at stop/close. See MOVIES.md."""
    _open(w, 'start_movie_recording')
    import os
    _check(isinstance(path, (str, os.PathLike)), 'The movie path must be a string.')
    _check(codec in _CODECS, "codec must be 'prores4444', 'prores422', 'hevc' or 'h264'.")
    s = _number(scale, 'scale must be 0.05 to 1.', lambda v: 0.05 <= v <= 1)
    _check(isinstance(clock,str) and clock in ('live','virtual'), "clock must be 'live' or 'virtual'.")
    _core.start_movie_recording(os.fspath(path), codec, s, int(_flag(sound, 'sound')), int(clock=='virtual'))


def stop_movie_recording(w):
    """report = stop_movie_recording(w)

    Waits for the last frames to be encoded and finishes the file. report: path,
    codec, width, height, frames (movie frames written), refreshes (its length in
    refreshes), refreshHz (the timebase: the display's nominal rate), duration
    (seconds), late (frames the display showed more than half a refresh after
    their aim: in the movie they are on time, live they were not), unreported,
    sound (whether the movie has a sound track), soundSeconds and soundLostSeconds
    (sound that did not reach the track: none, unless the Mac was overloaded)."""
    _open(w, 'stop_movie_recording')
    return _core.stop_movie_recording()


def movie_sound(movie, rate=None):
    """samples = movie_sound(movie[, rate])

    The movie's sound track, decoded: float32 (frames, channels), at most two
    channels, from the first frame's time (sound that starts later begins with
    silence), at `rate` Hz (default: the track's own). Sample i is heard at
    movie time i / rate, the time movie_frame_times uses."""
    m = _movie(movie)
    _check(m['info']['soundChannels'] > 0, 'The movie has no sound.')
    r = m['info']['soundRate'] if rate is None else _number(rate, 'rate must be 8000 to 384000 Hz.',
                                                            lambda v: 8000 <= v <= 384000)
    return _core.movie_sound(int(_real(movie)), r, 1.0, 0)


def close_movie(movie):
    """Releases a movie and the sounds made from it."""
    m = _movie(movie)
    _core.close_movie(int(_real(movie)))
    del _S['movies'][_real(movie)]
    for h in m['sounds'].values():
        try:
            _core.close_sound(h)
        except Exception:
            pass


# Audio lives in its own module; its functions are the package's.
from .audio import *          # noqa: E402,F401,F403
from .audio import __all__ as _audio_all   # noqa: E402
__all__ += _audio_all

from .imaging import *  # noqa: E402,F401,F403
from .imaging import __all__ as _imaging_all
__all__ += _imaging_all

# Setup tools are namespaces; importing them performs no hardware discovery.
from . import calibration, readiness  # noqa: E402,F401
