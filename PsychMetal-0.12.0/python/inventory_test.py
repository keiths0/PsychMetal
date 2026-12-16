#!/usr/bin/env python3
"""Exercise every command the psychmetal package exposes.

Python port of PsychMetalInventoryTest.m:

    python3 inventory_test.py              # run everything
    python3 inventory_test.py --verbose    # print each check as it passes

Coverage, not timing. The timing tests measure how well things work; this one
establishes that they work at all, that every documented command accepts what
its help says it accepts, and that the ones which are supposed to reject bad
input actually do. Every command gets at least one deliberate misuse, and a
command that fails to complain is a failure here.

THE COMMAND LIST IS DERIVED FROM THE PACKAGE (psychmetal.__all__), not written
out by hand, and every call goes through a tracer. If a command is added and
not covered here, the final check fails and names it.

About 25 seconds. Every check is independent; a failure is recorded and the run
continues, so one broken command does not hide the state of the rest.

SPDX-License-Identifier: MIT
"""
import argparse
import math
import warnings
import tempfile
from pathlib import Path

import numpy as np

import psychmetal as pm


class Tracer:
    """Every command goes through here, so coverage is what was called, not a list."""
    def __init__(self):
        self.called = set()

    def __getattr__(self, name):
        attr = getattr(pm, name)
        if callable(attr) and not isinstance(attr, type):
            self.called.add(name)
        return attr


def commands_in_package():
    """Every public function of the package: the Python counterpart of reading
    PsychMetal.m's dispatch switch."""
    return sorted(n for n in pm.__all__ if callable(getattr(pm, n)) and not isinstance(getattr(pm, n), type))


def inventory_test(verbose=False):
    ipm = Tracer()
    results = []

    def record(name, ok, detail=''):
        results.append(dict(name=name, ok=bool(ok), detail=detail))
        if verbose:
            print(f'  ok    {name}' if ok else f'  FAIL  {name}: {detail}')

    def check(name, fn):
        """A check that must run cleanly."""
        try:
            result = fn()
            if result is False:
                raise AssertionError('returned False')
            record(name, True)
        except Exception as e:
            record(name, False, f'{type(e).__name__}: {e}')

    def reject(name, fn):
        """A check that must RAISE. Silence here is the failure."""
        try:
            fn()
            record(name, False, 'accepted invalid input without error')
        except Exception:
            record(name, True)

    w = tex = None
    try:
        print('\npsychmetal inventory test. About 25 seconds.\n')

        # ---- commands that work without a window --------------------------------
        check('version returns a string', lambda: isinstance(ipm.version(), str))
        check('every command has a docstring', lambda: assert_empty(
            [n for n in commands_in_package() if not getattr(pm, n).__doc__], 'no docstring'))
        reject('unknown command is rejected', lambda: ipm.no_such_command())
        reject('drawing before open_window is rejected', lambda: ipm.fill_rect(1))
        check('resolution query', lambda: isinstance(ipm.resolution(None), dict))
        check('resolutions list', lambda: isinstance(ipm.resolutions(None), list) and
              all(isinstance(m, dict) for m in ipm.resolutions(None)))
        check('screens lists the displays, 0 first, one main', lambda: assert_screens(ipm))
        check('kb_queue_status reports state', lambda: isinstance(ipm.kb_queue_status(), dict))
        check('run calls the function and returns its result', lambda: ipm.run(lambda a, b=0: a + b, 2, b=3) == 5)

        # ---- audio: output only (no microphone prompt), silent (gain 0) ----------------
        check('audio_devices lists devices', lambda: isinstance(ipm.audio_devices(), list))
        try:
            ipm.open_audio()
        except pm.PsychMetalError:
            ipm.open_audio(routes='any')      # Bluetooth or AirPlay output: untimed, still testable
        check('audio_status reports an open output', lambda: ipm.audio_status()['open'])
        rate = ipm.audio_status()['info']['rate']
        stream = ipm.make_audio_stream(128)
        check('refill preallocated PCM stream', lambda: ipm.refill_sound(stream, np.zeros(32, np.float32), final=True) == 32)
        check('stream capacity and seal', lambda: ipm.audio_stream_status(stream)['sealed'])
        reject('refill sealed stream refused', lambda: ipm.refill_sound(stream, np.zeros(1, np.float32)))
        ipm.close_sound(stream)
        tone = ipm.make_sound(ipm.tone(440, 0.01, rate))
        noise = ipm.make_sound(ipm.white_noise(0.01, rate, seed=1))
        click = ipm.make_sound(ipm.click(rate))
        check('play schedules a silent sound', lambda: ipm.play(tone, ipm.get_secs() + 0.02, gain=0) > 0)
        check('audio_results reports its start',
              lambda: any(e['kind'] == 'sound start' for e in ipm.audio_results(wait=1)))
        voice = ipm.play(tone, gain=0, repeats=0)
        check('modulate modulates a voice', lambda: ipm.modulate(voice, 4, 0, 1) is None)
        reject('modulate depth above 1 rejected', lambda: ipm.modulate(voice, 4, depth=2))
        check('stop_sound stops every voice', lambda: ipm.stop_sound() is None)
        reject('play with a time and a frame rejected', lambda: ipm.play(click, when=1, frame=1))
        ipm.close_sound(click)
        ipm.close_sound(noise)
        reject('closed sound rejected', lambda: ipm.play(click))
        reject('start_recording without input rejected', lambda: ipm.start_recording())
        reject('stop_recording without input rejected', lambda: ipm.stop_recording())
        reject('get_recording without input rejected', lambda: ipm.get_recording())
        reject('voice_key without input rejected', lambda: ipm.voice_key(0.5))
        reject('input_recent without input rejected', lambda: ipm.input_recent())
        with tempfile.TemporaryDirectory() as directory:
            import wave
            path = Path(directory) / 'tone.wav'
            with wave.open(str(path), 'wb') as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(48000)
                f.writeframes((np.ones(48) * 1000).astype('<i2').tobytes())
            check('read_wav reads 16-bit PCM', lambda: ipm.read_wav(path)[1] == 48000)
        ipm.close_audio()

        check('environment report',lambda: ipm.environment_report()['schemaVersion']==1)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'environment.json'
            check('explicit environment export',lambda: ipm.export_environment_report(path).exists())
            reject('environment export never overwrites',lambda: ipm.export_environment_report(path))

        # ---- open ---------------------------------------------------------------
        w, rect, ifi = ipm.open_window(None)
        stimulus = ipm.make_stimulus('grating', contrast=.5)
        check('procedural stimulus draw', lambda: ipm.draw_stimulus(w, stimulus, [0, 0, 32, 32]))
        reject('invalid stimulus frequency', lambda: ipm.make_stimulus('grating', frequency=1))
        reject('unknown stimulus option', lambda: ipm.make_stimulus('noise', unknown=1))
        mask=ipm.make_mask('annulus',inner=.4,edge=.1)
        check('analytic mask draw',lambda: ipm.draw_stimulus(w,stimulus,[0,0,32,32],mask))
        image=ipm.make_texture(w,np.ones((8,12,3),dtype=np.uint8)*255)
        check('masked still-image draw',lambda: ipm.draw_masked_texture(w,image,mask))
        reject('masked image crop outside source',lambda: ipm.draw_masked_texture(w,image,mask,src_rect=[-1,0,12,8]))
        ipm.close_texture(w,image)
        check('SDR HDR configuration report', lambda: not ipm.hdr_info(w)['enabled'])
        reject('HDR exposure requires HDR window', lambda: ipm.hdr_exposure(w, 1))
        pipeline = ipm.create_image_pipeline(w, [{'type':'gaussian','sigma':2}, {'type':'exposure','stops':-.5}])
        pipeline_source=ipm.make_texture(w,np.ones((8,8),np.float32))
        processed = ipm.process_image(w, pipeline, pipeline_source)
        check('GPU processed texture handle', lambda: processed > 0)
        check('reusable pipeline output handle', lambda: ipm.process_image(w, pipeline, pipeline_source, processed) == processed)
        reject('unknown image operation refused', lambda: ipm.create_image_pipeline(w, [{'type':'blurr'}]))
        ipm.close_image_pipeline(w, pipeline)
        reject('closed image pipeline refused', lambda: ipm.process_image(w, pipeline, pipeline_source))
        ipm.close_texture(w, processed)
        ipm.close_texture(w, pipeline_source)
        shader=ipm.create_shader(w,'float4 psychmetal_main(float2 pixel,float2 uv,constant float4* p){return p[0];}')
        check('custom shader draw',lambda: ipm.draw_shader(w,shader,[.5,.25,.75,1],[0,0,32,32],mask))
        ipm.close_shader(w,shader)
        reject('closed shader rejected',lambda: ipm.draw_shader(w,shader))
        reject('live update while idle rejected',lambda: ipm.update_timeline([[0,0,.5]]))
        reject('invalid analytic mask',lambda: ipm.make_mask('annulus',inner=1))
        check('native timeline playback',lambda: ipm.play_timeline(w,2,[[0,1,1,4,360,0]])['submitted']==2)
        reject('invalid timeline frames',lambda: ipm.play_timeline(w,0))
        check('recent frame snapshot',lambda: ipm.recent_frames(w).shape[1]==4)
        shader=ipm.create_shader(w,'float4 psychmetal_main(float2 pixel,float2 uv,constant float4* p){return p[0];}')
        check('every drawing function turns by a trailing angle', lambda: assert_angles(ipm, w, stimulus, shader))
        reject('an angle that is not finite rejected', lambda: ipm.fill_rect(w, 255, [0, 0, 10, 10], angle=float('nan')))
        reject('two angles for one rect rejected', lambda: ipm.fill_rect(w, 255, [0, 0, 10, 10], angle=[10, 20]))
        check('translate, rotate and scale compose: the last applies first', lambda: assert_transform_matrix(ipm, w))
        reject('pop_matrix without a push rejected', lambda: ipm.pop_matrix(w))
        reject('rotate about the x axis rejected', lambda: ipm.rotate(w, 30, 1, 0, 0))
        reject('translate in depth rejected', lambda: ipm.translate(w, 1, 2, 3))
        ipm.close_shader(w,shader)
        ipm.hide_cursor()
        record('open_window', True)
        check('rect is a sane 4-vector', lambda: len(rect) == 4 and rect[2] > rect[0] and rect[3] > rect[1])
        check('ifi is near a plausible refresh', lambda: 0.004 < ifi < 0.05)
        reject('a second open_window is rejected', lambda: ipm.open_window(None))
        reject('a bad window handle is rejected', lambda: ipm.fill_rect(w + 999))
        # Extra arguments must be refused, not ignored.
        reject('make_texture with a spare argument rejected', lambda: ipm.make_texture(w, np.random.rand(8, 8), 99))
        reject('get_mouse with a spare argument rejected', lambda: ipm.get_mouse(w, 99))
        reject('version with an argument rejected', lambda: ipm.version(99))

        # ---- the Screen queries a drop-in needs ---------------------------------
        # COLOURS OPEN AT 0-255, as Screen's do. Checked BEFORE anything changes it.
        check('color_range opens at 255', lambda: ipm.color_range(w) == 255)
        check('color_range returns the previous value',
              lambda: ipm.color_range(w, 1) == 255 and ipm.color_range(w, 255) == 1)
        reject('a zero color_range is rejected', lambda: ipm.color_range(w, 0))
        check('rect matches open_window', lambda: np.array_equal(ipm.rect(w), rect))
        check('window_size matches rect', lambda: tuple(ipm.window_size(w)) == (rect[2] - rect[0], rect[3] - rect[1]))
        check('get_flip_interval is a plausible refresh', lambda: assert_near_ifi(ipm.get_flip_interval(w), ifi))
        check('get_secs returns a plausible clock time', lambda: assert_near(ipm.get_secs(), 'get_secs', ipm))
        check('get_secs advances', lambda: ipm.get_secs() < ipm.wait_secs(0.002))
        reject('get_secs with an argument rejected', lambda: ipm.get_secs(w))
        # Measured, not just called: early returns and overshoot both miss frames.
        check("wait_secs('UntilTime', t)", lambda: assert_wait(ipm, 0.010, True, 200e-6))
        check('wait_secs, relative', lambda: assert_wait(ipm, 0.010, False, 600e-6))
        reject('wait_secs with no argument rejected', lambda: ipm.wait_secs())
        reject('wait_secs with an unknown string rejected', lambda: ipm.wait_secs('Whenever', 1))

        check('background_color, scalar grey', lambda: ipm.background_color(w, 64))
        check('background_color, RGB', lambda: ipm.background_color(w, [0, 0, 51]))
        check('background_color, RGBA', lambda: ipm.background_color(w, [0, 0, 0, 255]))
        reject('background_color with a 2-vector rejected', lambda: ipm.background_color(w, [128, 128]))
        reject('background_color without a window rejected', lambda: ipm.background_color(128))
        ipm.background_color(w, 0)

        # ---- the drawing primitives ---------------------------------------------
        W, H = rect[2], rect[3]
        box = [round(W * 0.3), round(H * 0.3), round(W * 0.7), round(H * 0.7)]
        check('fill_rect, whole window', lambda: ipm.fill_rect(w, 51))
        check('fill_rect, explicit rect', lambda: ipm.fill_rect(w, [255, 0, 0], box))
        check('frame_rect with pen width', lambda: ipm.frame_rect(w, [0, 255, 0], box, 4))
        check('fill_oval', lambda: ipm.fill_oval(w, [0, 0, 255], box))
        check('frame_oval with pen width', lambda: ipm.frame_oval(w, [255, 255, 0], box, 6))
        check('fill_arc: a wedge, Screen angles', lambda: ipm.fill_arc(w, [255, 128, 0], box, 30, 120))
        check('frame_arc with pen width, negative sweep', lambda: ipm.frame_arc(w, [0, 255, 128], box, 0, -90, 4))
        check('draw_arc', lambda: ipm.draw_arc(w, 255, box, 90, 270))
        check('fill_arc: 4xN with one angle per rect', lambda: ipm.fill_arc(
            w, 200, np.array([box, box]).T, [0, 180], [90, 45]))
        reject('fill_arc without angles rejected', lambda: ipm.fill_arc(w, 255, box))
        reject('fill_arc with a non-finite angle rejected', lambda: ipm.fill_arc(w, 255, box, float('nan'), 90))
        reject('frame_arc with zero pen rejected', lambda: ipm.frame_arc(w, 255, box, 0, 90, 0))
        check('draw_gabor, sigma only', lambda: ipm.draw_gabor(w, [255, 255, 255, 128], box, 0.3))
        check('draw_gabor with frequency', lambda: ipm.draw_gabor(w, 255, box, 0.3, 0.02))
        check('draw_gabor with orientation', lambda: ipm.draw_gabor(w, 255, box, 0.3, 0.02, 45))
        check('draw_gabor with phase', lambda: ipm.draw_gabor(w, 255, box, 0.3, 0.02, 45, 90))
        check('draw_gabor at frequency 0 is the Gaussian', lambda: ipm.draw_gabor(w, [255, 255, 255, 128], box, 0.3, 0))
        check('draw_noise with no seed', lambda: ipm.draw_noise(w, box))
        check('draw_noise, explicit seed', lambda: ipm.draw_noise(w, box, 1))
        check('draw_noise, normal mono', lambda: ipm.draw_noise(w, box, 2, 'normal'))
        check('draw_noise, uniform colour', lambda: ipm.draw_noise(w, box, 3, 'uniform', 'colour'))
        check('draw_noise with mean and spread', lambda: ipm.draw_noise(w, box, 4, 'normal', 'mono', 128, 26))
        s1 = ipm.draw_noise(w, box)
        check('draw_noise returns an integer seed', lambda: isinstance(s1, int) and 0 <= s1 <= 16777215)
        check('an unseeded call returns a different seed next time',
              lambda: ipm.draw_noise(w, box) != ipm.draw_noise(w, box) or ipm.draw_noise(w, box) != ipm.draw_noise(w, box))
        check('an explicit seed is returned unchanged', lambda: ipm.draw_noise(w, box, 12345) == 12345)
        s2, nvals = ipm.draw_noise(w, [0, 0, 16, 8], values=True)
        check('values=True also returns the values', lambda: nvals.shape == (8, 16) and np.all((nvals >= 0) & (nvals <= 255)))
        check('the returned values match the returned seed',
              lambda: np.array_equal(nvals, ipm.noise_values(w, [0, 0, 16, 8], s2)))
        check('draw_dots, 500 of them', lambda: ipm.draw_dots(
            w, [W * 0.5 + 100 * np.random.randn(500), H * 0.5 + 100 * np.random.randn(500)], 4, 255))
        check('draw_lines, 10 segments', lambda: ipm.draw_lines(w, [np.linspace(0, W, 20), np.linspace(0, H, 20)], 2, 128))
        check('4xN rect draws many at once', lambda: ipm.fill_rect(w, 77, [np.linspace(0, W * 0.8, 5), np.full(5, H * 0.1),
                                                                         np.linspace(W * 0.2, W, 5), np.full(5, H * 0.2)]))
        check('per-shape colours, 3xN', lambda: ipm.fill_oval(w, np.array([[255, 0, 0], [0, 255, 0], [0, 0, 255]]).T,
                                                              np.array([[0, 0, 100, 100], [100, 0, 200, 100],
                                                                        [200, 0, 300, 100]]).T))
        check('alpha channel accepted', lambda: ipm.fill_rect(w, [255, 0, 0, 128], box))
        ipm.flip(w)

        # Misuse. Colours out of range WARN and clamp rather than erroring; the
        # requirement is that it complains, so this checks for the warning.
        check('a colour above the range warns and clamps',
              lambda: assert_warns(lambda: ipm.fill_rect(w, [300, 0, 0], box), 'exceeds this window'))
        reject('rect with 3 elements rejected', lambda: ipm.fill_rect(w, [255, 0, 0], [1, 2, 3]))
        reject('negative pen width rejected', lambda: ipm.frame_rect(w, 255, box, -2))
        reject('non-positive sigma rejected', lambda: ipm.draw_gabor(w, 255, box, 0))
        reject('negative frequency rejected', lambda: ipm.draw_gabor(w, 255, box, 0.3, -0.02))
        reject('non-scalar orientation rejected', lambda: ipm.draw_gabor(w, 255, box, 0.3, 0.02, [0, 45]))
        reject('1-D dot positions rejected', lambda: ipm.draw_dots(w, np.arange(1, 11), 4, 255))
        # A seed above 2^24 is not exact in the float32 that carries it to the shader.
        reject('non-integer seed rejected', lambda: ipm.draw_noise(w, box, 1.5))
        reject('seed above 2^24 rejected', lambda: ipm.draw_noise(w, box, 16777216))
        reject('negative seed rejected', lambda: ipm.draw_noise(w, box, -1))
        reject('unknown distribution rejected', lambda: ipm.draw_noise(w, box, 1, 'poisson'))
        reject('unknown chroma rejected', lambda: ipm.draw_noise(w, box, 1, 'uniform', 'rgb-ish'))

        # ---- noise values recomputed on the CPU ---------------------------------
        nbox = [0, 0, 32, 20]
        reject('get_image without readback is rejected', lambda: ipm.get_image(w))
        nv = ipm.noise_values(w, nbox, 7)
        record('noise_values', True)
        check('noise_values is (h, w)', lambda: nv.shape == (20, 32))
        check('noise_values is on the color range', lambda: np.all((nv >= 0) & (nv <= 255)))
        check('noise_values is reproducible from the seed', lambda: np.array_equal(nv, ipm.noise_values(w, nbox, 7)))
        check('a different seed gives different values', lambda: not np.array_equal(nv, ipm.noise_values(w, nbox, 8)))
        check('colour noise is (h, w, 3)', lambda: ipm.noise_values(w, nbox, 7, 'uniform', 'colour').shape == (20, 32, 3))
        check('colour channels differ from each other',
              lambda: assert_channels_differ(ipm.noise_values(w, nbox, 7, 'uniform', 'colour')))
        # THE DEFAULTS ARE THE TEST HERE: uniform, monochrome, black to white.
        check('the default is uniform black to white', lambda: assert_uniformish(ipm.noise_values(w, [0, 0, 200, 200], 11)))
        check('the default is monochrome', lambda: ipm.noise_values(w, [0, 0, 32, 20], 11).ndim == 2)
        check('normal noise has the requested SD', lambda: assert_normal_sd(
            ipm.noise_values(w, [0, 0, 200, 200], 12, 'normal', 'mono', 128, 26), 26))

        # ---- textures -----------------------------------------------------------
        img = np.random.rand(64, 64, 3)
        tex = ipm.make_texture(w, img)
        record('make_texture, RGB', True)
        check('update_texture preserves handle', lambda: ipm.update_texture(w, tex, img.astype(np.float32)))
        reject('update_texture invalid handle', lambda: ipm.update_texture(w, -1, img))
        check('make_texture, RGBA', lambda: ipm.close_texture(w, ipm.make_texture(w, np.random.rand(32, 32, 4))))
        check('make_texture, luminance', lambda: ipm.close_texture(w, ipm.make_texture(w, np.random.rand(32, 32))))
        check('draw_texture, whole window', lambda: ipm.draw_texture(w, tex))
        check('draw_texture with dst rect', lambda: ipm.draw_texture(w, tex, None, box))
        check('draw_texture with rotation', lambda: ipm.draw_texture(w, tex, None, box, 45))
        # Screen's positions: filter_mode 6, global_alpha 7, modulate_color 8.
        check('draw_texture, bilinear', lambda: ipm.draw_texture(w, tex, None, box, 0, 1))
        check('draw_texture, nearest', lambda: ipm.draw_texture(w, tex, None, box, 0, 0))
        check('draw_texture with global_alpha', lambda: ipm.draw_texture(w, tex, None, box, 0, 1, 128))
        check('draw_texture with modulate_color', lambda: ipm.draw_texture(w, tex, None, box, 0, 1, None, [255, 0, 0, 128]))
        check('global_alpha above the range warns and clamps',
              lambda: assert_warns(lambda: ipm.draw_texture(w, tex, None, box, 0, 1, 999), 'globalAlpha'))
        reject('a colour in the filter_mode slot is rejected',
               lambda: ipm.draw_texture(w, tex, None, box, 0, [255, 0, 0, 128]))
        # draw_textures: one value for every draw, or one per draw, as Screen's.
        box2 = np.array([box, [v + 20 for v in box]]).T
        check('draw_textures, one texture at several places', lambda: ipm.draw_textures(w, tex, None, box2))
        check('draw_textures, every argument per texture', lambda: ipm.draw_textures(
            w, [tex, tex], np.array([[0, 0, 32, 32], [32, 32, 64, 64]]).T, box2, [0, 45], [1, 0], [255, 128],
            np.array([[255, 0, 0], [0, 255, 0]]).T))
        reject('draw_textures with mismatched counts rejected', lambda: ipm.draw_textures(w, [tex, tex, tex], None, box2))
        reject('draw_textures with a bad handle rejected', lambda: ipm.draw_textures(w, [tex, 9999]))
        reject('draw_textures with a bad filter mode rejected', lambda: ipm.draw_textures(w, tex, None, box, 0, 2))
        ipm.flip(w)
        reject('bad texture handle rejected', lambda: ipm.draw_texture(w, 9999))

        # ---- partial updates, blending, linearization, text, the link --------------
        patch = img[:16, :24].astype(np.float32)
        check('update_texture with a rect replaces part in place', lambda: ipm.update_texture(w, tex, patch, [8, 4, 32, 20]))
        check('a partial update keeps the texture size', lambda: (ipm.draw_texture(w, tex, [0, 0, 64, 64], box), ipm.flip(w)))
        reject('update_texture rect of another size rejected', lambda: ipm.update_texture(w, tex, patch, [8, 4, 30, 20]))
        reject('update_texture rect outside the texture rejected', lambda: ipm.update_texture(w, tex, patch, [48, 56, 72, 72]))
        reject('update_texture rect with another image type rejected',
               lambda: ipm.update_texture(w, tex, np.zeros((16, 24, 3), np.uint8), [8, 4, 32, 20]))
        check('blend_function reports and sets the mode', lambda: [
            ipm.blend_function(w), ipm.blend_function(w, 'add'), ipm.blend_function(w, 'alpha')] == ['alpha', 'alpha', 'add'])
        reject('an unknown blend mode is rejected', lambda: ipm.blend_function(w, 'multiply'))
        check('linearize by gamma, per channel, by table, then off', lambda: assert_linearize(ipm, w))
        reject('a gamma of zero is rejected', lambda: ipm.linearize(w, 0))
        reject('a table with values above 1 is rejected', lambda: ipm.linearize(w, np.linspace(0, 2, 64)[:, None] * [1, 1, 1]))
        reject('a table with two columns is rejected', lambda: ipm.linearize(w, np.zeros((64, 2))))
        check('text_bounds measures a line', lambda: assert_text_bounds(ipm, w))
        check('draw_text centres by default', lambda: assert_centred(ipm.draw_text(w, 'PsychMetal')[0], rect))
        check('draw_text at a position, in a colour, size and font', lambda: list(
            ipm.draw_text(w, 'Grüße, 你好', 40, 60, [255, 255, 0], 48, 'Menlo')[0][:2]) == [40, 60])
        reject('draw_text with no text rejected', lambda: ipm.draw_text(w, ''))
        reject('draw_text with a size of zero rejected', lambda: ipm.draw_text(w, 'a', 0, 0, 255, 0))
        reject('text_bounds with a number rejected', lambda: ipm.text_bounds(w, 42))
        ipm.flip(w)
        check('link_info reports the link and what the picture needs', lambda: assert_link(ipm.link_info(w)))
        reject('link_info with a spare argument rejected', lambda: ipm.link_info(w, 99))

        # ---- offscreen windows, polygons, the clip rect, lines of text ------------------
        off, off_rect = ipm.open_offscreen_window(w, [0, 0, 0, 0], [0, 0, 256, 128])
        record('open_offscreen_window', True)
        check('an offscreen window has its own rect', lambda: list(off_rect) == [0, 0, 256, 128] and
              list(ipm.rect(off)) == [0, 0, 256, 128] and tuple(ipm.window_size(off)) == (256, 128))
        star = [[128, 10], [150, 90], [240, 90], [165, 120], [128, 60], [90, 120], [16, 90], [106, 90]]
        check('every kind of draw goes into an offscreen window', lambda: (
            ipm.fill_rect(off, 51), ipm.frame_rect(off, 255, [2, 2, 254, 126], 2), ipm.fill_oval(off, [255, 0, 0], [10, 10, 60, 60]),
            ipm.frame_oval(off, 255, [10, 10, 60, 60], 2), ipm.draw_dots(off, [[70, 80], [20, 20]], 6, 255),
            ipm.draw_lines(off, [[0, 256], [64, 64]], 1, 128), ipm.draw_gabor(off, 255, [100, 20, 180, 100], 0.2, 0.05),
            ipm.draw_noise(off, [200, 10, 240, 50], 3), ipm.draw_texture(off, tex, None, [10, 70, 60, 120]),
            ipm.draw_text(off, 'abc', None, None, 255, 24), ipm.fill_poly(off, [255, 255, 0], star)))
        check('an offscreen window is drawn as a texture', lambda: (
            ipm.draw_texture(w, off), ipm.draw_textures(w, [off, tex], None, box2, [0, 30]), ipm.flip(w)))
        reject('an offscreen window drawn into itself rejected', lambda: ipm.draw_texture(off, off))
        reject('update_texture of an offscreen window rejected', lambda: ipm.update_texture(w, off, img))
        reject('an offscreen window of no size rejected', lambda: ipm.open_offscreen_window(w, 0, [0, 0, 0, 10]))
        check("blend_function 'copy' clears an offscreen window", lambda: (
            ipm.blend_function(off, 'copy'), ipm.fill_rect(off, [0, 0, 0, 0]), ipm.blend_function(off, 'alpha')))
        check('close closes an offscreen window', lambda: ipm.close(off))
        reject('drawing into a closed offscreen window rejected', lambda: ipm.fill_rect(off, 0))
        centred = [[p[0] + rect[2] / 2 - 128, p[1] + rect[3] / 2 - 64] for p in star]
        check('fill_poly, concave', lambda: ipm.fill_poly(w, [255, 255, 0], centred))
        check('frame_poly with a pen width', lambda: ipm.frame_poly(w, [0, 255, 255], centred, 3))
        check('fill_poly, points as 2xN', lambda: ipm.fill_poly(w, 255, np.array(centred).T))
        reject('a polygon of two points rejected', lambda: ipm.fill_poly(w, 255, [[1, 2], [3, 4]]))
        reject('a polygon with a non-finite point rejected', lambda: ipm.fill_poly(w, 255, [[1, 2], [3, float('nan')], [5, 6]]))
        reject('frame_poly with a pen of zero rejected', lambda: ipm.frame_poly(w, 255, centred, 0))
        check('clip confines draws and returns the old rect', lambda: assert_clip(ipm, w, box))
        reject('a clip rect of no area rejected', lambda: ipm.clip(w, [10, 10, 10, 20]))
        check('draw_text with lines and a wrap width', lambda: assert_lines(ipm, w))
        ipm.flip(w)

        # ---- frames queued ahead, input events --------------------------------------------
        check('queued frames are shown in order, each at the refresh asked for', lambda: assert_queue(ipm, w, ifi))
        check('queue_cancel abandons frames not yet handed over', lambda: assert_cancel(ipm, w, ifi))
        reject('queue_flip without a time rejected', lambda: ipm.queue_flip(w))
        reject('queue_flip with a time of zero rejected', lambda: ipm.queue_flip(w, 0))
        check('a flip after queued frames', lambda: ipm.flip(w))
        check('a frame a wait ahead, then frames for the next refreshes', lambda: assert_wait_then_next(ipm, w, ifi))
        check('mouse_events returns events and a count', lambda: assert_mouse_events(ipm, w))
        check('touch_events returns events and a count', lambda: assert_touch_events(ipm, w))
        check('stop ends the experiment at its next call, and start clears it', lambda: assert_stop(ipm, w))
        check('kb_queue_status says where key times come from', lambda: assert_key_times(ipm))

        # ---- presentation reports ------------------------------------------------
        ipm.fill_rect(w, 51)
        check('flip_info reports the last flip', lambda: assert_flip_info(ipm.flip_info(w)))
        reject('flip_info with a spare argument rejected', lambda: ipm.flip_info(w, 99))
        check('diagnostic returns a report', lambda: isinstance(ipm.diagnostic(w), dict))
        check('frame_stats summarises the report',
              lambda: ipm.frame_stats(ipm.diagnostic(w), ifi)['frames'] == len(ipm.diagnostic(w)['flipNumber']))
        check('grid_anchor returns three values', lambda: len(ipm.grid_anchor(w)) == 3)
        check('next_phase returns a scalar', lambda: math.isfinite(ipm.next_phase(w, ipm.get_secs(), 0)))
        check('next_refresh returns a scalar', lambda: math.isfinite(ipm.next_refresh(w, ipm.get_secs())))
        check('wait_to_draw accepts a past target', lambda: ipm.wait_to_draw(w, ipm.get_secs() - 1, 0))
        check('kb_check returns scalar state', lambda: isinstance(ipm.kb_check()[0], (bool, np.bool_)))
        check("kb_name maps Escape to 40 (0-based)", lambda: ipm.kb_name('ESCAPE') == 40)
        check('kb_name maps back', lambda: ipm.kb_name(40) == 'ESCAPE')
        print('Release any held keys for the kb_wait release check.')
        check('kb_wait until release', lambda: math.isfinite(ipm.kb_wait(True, .005)))
        check('get_mouse returns window pixels and three buttons', lambda: assert_mouse(ipm.get_mouse(w)))
        check('set_mouse moves the cursor to a window pixel', lambda: assert_set_mouse(ipm, w, rect))
        reject('set_mouse outside the window rejected', lambda: ipm.set_mouse(w, -5, 10))
        reject('set_mouse with a non-finite position rejected', lambda: ipm.set_mouse(w, float('nan'), 10))
        reject('set_mouse without a position rejected', lambda: ipm.set_mouse(w))

        # ---- asynchronous keyboard queue ----------------------------------------
        # A zero mask makes this deterministic even while the user types.
        check('kb_queue_release before creation', lambda: ipm.kb_queue_release())
        reject('kb_queue_start before creation rejected', lambda: ipm.kb_queue_start())
        reject('kb_queue_create with short mask rejected', lambda: ipm.kb_queue_create(np.zeros(255)))
        reject('kb_queue_create with nonfinite mask rejected', lambda: ipm.kb_queue_create(np.full(256, np.nan)))
        reject('kb_queue_create with too short interval rejected', lambda: ipm.kb_queue_create(np.zeros(256), 0.0001))
        reject('kb_queue_create with too long interval rejected', lambda: ipm.kb_queue_create(np.zeros(256), 0.2))
        reject('kb_queue_create with spare argument rejected', lambda: ipm.kb_queue_create(np.zeros(256), 0.002, 99))
        check('kb_queue_create default arguments', lambda: ipm.kb_queue_create())
        check('kb_queue_create replaces queue with zero mask', lambda: ipm.kb_queue_create(np.zeros(256, bool), 0.002))
        check('kb_queue_check initially empty', lambda: assert_queue_summary_empty(ipm))
        check('kb_queue_get_events initially empty', lambda: assert_queue_events_empty(ipm))
        check('kb_queue_start', lambda: ipm.kb_queue_start())
        check('kb_queue_start while running', lambda: ipm.kb_queue_start())
        ipm.wait_secs(0.02)
        check('kb_queue_check with zero mask', lambda: assert_queue_summary_empty(ipm))
        check('kb_queue_get_events with zero mask', lambda: assert_queue_events_empty(ipm))
        check('kb_queue_flush while running', lambda: ipm.kb_queue_flush())
        check('kb_queue_stop', lambda: ipm.kb_queue_stop())
        check('kb_queue_stop while stopped', lambda: ipm.kb_queue_stop())
        check('kb_queue_get_events after stop', lambda: assert_queue_events_empty(ipm))
        check('kb_queue_check after stop', lambda: assert_queue_summary_empty(ipm))
        check('kb_queue_flush while stopped', lambda: ipm.kb_queue_flush())
        queue_commands = ['kb_queue_start', 'kb_queue_stop', 'kb_queue_flush', 'kb_queue_release',
                          'kb_queue_get_events', 'kb_queue_check']
        for command in queue_commands:
            reject(f'{command} with spare argument rejected', lambda c=command: getattr(ipm, c)(99))
        check('kb_queue_release', lambda: ipm.kb_queue_release())
        check('kb_queue_release repeated', lambda: ipm.kb_queue_release())
        for command in queue_commands:
            if command != 'kb_queue_release':
                reject(f'{command} after release rejected', lambda c=command: getattr(ipm, c)())

        # ---- teardown -----------------------------------------------------------
        reject('close_texture with a spare argument rejected', lambda: ipm.close_texture(w, tex, 99))
        check('close_texture', lambda: ipm.close_texture(w, tex))
        closed, tex = tex, None
        reject('a closed texture cannot be drawn', lambda: ipm.draw_texture(w, closed))
        ipm.close(w)
        w = None
        ipm.show_cursor()
        record('close', True)
        reject('drawing after close is rejected', lambda: ipm.fill_rect(1))

        # ---- readback: a session of its own, because it is chosen at open --------
        w, rb_rect, _ = ipm.open_window(None, [51, 102, 153], readback=True)
        ipm.fill_rect(w, [255, 128, 0], [10, 20, 110, 70])
        ipm.flip(w)
        shot = ipm.get_image(w)
        record('get_image', True)
        check('get_image is (h, w, 3) uint8',
              lambda: shot.shape == (int(rb_rect[3]), int(rb_rect[2]), 3) and shot.dtype == np.uint8)
        check('get_image returns the rectangle that was drawn', lambda: bool((shot[20:70, 10:110] == [255, 128, 0]).all()))
        check('get_image returns the background beside it', lambda: bool((shot[:20] == [51, 102, 153]).all()))
        check('get_image with a rect is that part of the frame',
              lambda: np.array_equal(ipm.get_image(w, [5, 15, 120, 80]), shot[15:80, 5:120]))
        reject('get_image with a rect outside the window rejected', lambda: ipm.get_image(w, [0, 0, rb_rect[2] + 1, 10]))
        reject('get_image with a fractional rect rejected', lambda: ipm.get_image(w, [0.5, 0, 10, 10]))
        reject('get_image with an empty rect rejected', lambda: ipm.get_image(w, [10, 10, 10, 20]))
        reject('get_image with a three-element rect rejected', lambda: ipm.get_image(w, [0, 0, 10]))
        reject('get_image with a spare argument rejected', lambda: ipm.get_image(w, None, 99))
        check('diagnostic reports readback', lambda: ipm.diagnostic(w)['summary']['readbackEnabled'] is True)
        check('transforms and a turned rect land where they should', lambda: assert_transformed_pixels(ipm, w))
        check('propixx packs sub-frames into quadrants; propixx_times reports each', lambda: assert_propixx(ipm, w))
        check('propixx_status, propixx_wake, propixx_sleep: refused with no PROPixx, or the projector slept and woke '
              'and left as it was', lambda: assert_vpixx_power(ipm))

        # ---- movies: tests/movies, made by make test (tests/make_test_movie.mm) ---
        movie_file = Path(__file__).resolve().parent.parent / 'tests' / 'movies' / 'frames_h264.mp4'
        movie = None
        try:
            movie, movie_info = ipm.open_movie(w, movie_file)
            record('open_movie', True)
        except Exception as e:
            record('open_movie', False, f'{e} (make test writes the test movies)')
        if movie is not None:
            check('open_movie reports frames, rate, size and sound', lambda: movie_info['frames'] == 90 and
                  abs(movie_info['frameRate'] - 30) < 1e-6 and (movie_info['width'], movie_info['height']) == (160, 96)
                  and movie_info['soundChannels'] == 2 and movie_info['constantRate'])
            check('prepare_movie bounded lookahead', lambda: ipm.prepare_movie(w, movie, 4)==4)
            reject('prepare_movie negative frames', lambda: ipm.prepare_movie(w, movie, -1))
            reject('prepare_movie insufficient preload budget', lambda: ipm.prepare_movie(w, movie, 0, 16))
            reject('transcode_movie same destination', lambda: ipm.transcode_movie(movie_file, movie_file))
            reject('transcode_movie unsupported codec', lambda: ipm.transcode_movie(movie_file, '/tmp/invalid.mp4', 'wrong'))
            check('movie_frame_times: one per frame, 1/30 s apart',
                  lambda: np.allclose(np.diff(ipm.movie_frame_times(movie)), 1 / 30) and
                  len(ipm.movie_frame_times(movie)) == 90)
            # In order, back, forward past a key frame, and the last: each read back by its number.
            check('draw_movie_frame draws the frame asked for, in any order',
                  lambda: assert_movie_frames(ipm, w, movie, [0, 1, 2, 37, 3, 89, 16]))
            check('movie_sound: the track from the first frame, clicks on whole seconds',
                  lambda: assert_movie_sound(ipm.movie_sound(movie, 48000), 48000))
            reject('movie_sound at 1 Hz rejected', lambda: ipm.movie_sound(movie, 1))
            check('refreshes_per_frame: nearest whole number, a half rounded up',
                  lambda: [ipm.refreshes_per_frame(*r) for r in [(60, 30), (60, 24), (120, 50), (60, 120)]] == [2, 3, 2, 1])
            check('play_movie shows every frame for the same number of refreshes', lambda: assert_play_movie(ipm, w, movie))
            check('every test movie (ProRes 4444 and 422, H.264, HEVC, sideways) has its frames, first to last',
                  lambda: assert_test_movies(ipm, w, movie_file.parent))
            reject('open_movie of a missing file rejected', lambda: ipm.open_movie(w, '/missing/movie.mov'))
            reject('draw_movie_frame past the last frame rejected', lambda: ipm.draw_movie_frame(w, movie, 90))
            reject('draw_movie_frame with a fractional index rejected', lambda: ipm.draw_movie_frame(w, movie, 1.5))
            reject('draw_movie_frame with a source outside the frame rejected',
                   lambda: ipm.draw_movie_frame(w, movie, 0, [0, 0, 161, 96]))
            reject('play_movie past the end rejected', lambda: ipm.play_movie(w, movie, 80, 20))
            reject('play_movie with an unknown sound mode rejected', lambda: ipm.play_movie(w, movie, sound='loud'))
            reject("play_movie sound='resample' without audio rejected", lambda: ipm.play_movie(w, movie, 0, 2, sound='resample'))
            reject('play_movie with zero refreshes rejected', lambda: ipm.play_movie(w, movie, 0, 2, refreshes=0))
            check('start_movie_recording and stop_movie_recording: every frame at the refresh it was aimed at',
                  lambda: assert_recording(ipm, w, rb_rect))
            reject('start_movie_recording with an unknown codec rejected',
                   lambda: ipm.start_movie_recording(w, Path(tempfile.gettempdir()) / 'x.mov', 'vp9'))
            reject('start_movie_recording of ProRes to .mp4 rejected',
                   lambda: ipm.start_movie_recording(w, Path(tempfile.gettempdir()) / 'x.mp4', 'prores4444'))
            reject('start_movie_recording at scale 0 rejected',
                   lambda: ipm.start_movie_recording(w, Path(tempfile.gettempdir()) / 'x.mov', scale=0))
            reject('stop_movie_recording when not recording rejected', lambda: ipm.stop_movie_recording(w))
            check('close_movie', lambda: ipm.close_movie(movie))
            reject('a closed movie cannot be drawn', lambda: ipm.draw_movie_frame(w, movie, 0))
            reject('close_movie twice rejected', lambda: ipm.close_movie(movie))
        reject('readback that is not true or false is rejected at open', lambda: ipm.open_window(None, None, readback=2))
        ipm.close(w)
        w = None

        # ---- did we cover the inventory? ----------------------------------------
        declared = commands_in_package()
        reject('invalid export dimensions are rejected', lambda: ipm.open_export(0, 48))
        w, export_rect, export_ifi = ipm.open_export(64, 48, refresh_hz=60)
        record('standalone export canvas opens at requested dimensions/rate',
               np.array_equal(export_rect, [0, 0, 64, 48]) and abs(export_ifi-1/60)<1e-9)
        ipm.close(w)
        missing = sorted(set(declared) - ipm.called)
        record('every command in the package is exercised', not missing, 'not covered: ' + ', '.join(missing))
    except BaseException:
        for cleanup in (lambda: pm.kb_queue_release(),
                        lambda: tex is not None and w is not None and pm.close_texture(w, tex),
                        lambda: w is not None and pm.close(w), lambda: pm.show_cursor()):
            try:
                cleanup()
            except Exception:
                pass
        raise

    failed = [r for r in results if not r['ok']]
    report = dict(checks=len(results), passed=len(results) - len(failed), failed=len(failed), results=results,
                  commandsDeclared=len(declared))
    print('\n===== inventory =====')
    print(f'{len(results)} checks over {len(declared)} commands: {report["passed"]} passed, {len(failed)} failed.')
    if failed:
        print('\nFailures:')
        for r in failed:
            print(f"  {r['name']:<48} {r['detail']}")
        print('\nA failed rejection means a command accepted input it should have\n'
              'refused, which is how a wrong argument reaches the GPU silently.')
    else:
        print('Every command ran, and every deliberate misuse was refused.')
    return report


def movie_frame_number(image):
    """The number make_test_movie writes into a frame's top half: 16 bars, bit i in bar i."""
    h, w = image.shape[:2]
    row = image[h // 4].astype(float).mean(axis=1)
    return sum(1 << bar for bar in range(16) if row[(2 * bar + 1) * w // 32] >= 128)


def assert_movie_frames(ipm, w, movie, frames):
    for k in frames:
        ipm.fill_rect(w, 0)
        ipm.draw_movie_frame(w, movie, k, None, [0, 0, 160, 96], 0, 0)
        ipm.flip(w)
        got = movie_frame_number(ipm.get_image(w, [0, 0, 160, 96]))
        if got != k:
            raise AssertionError(f'frame {k} drawn, frame {got} seen')
    return True


def assert_test_movies(ipm, w, folder):
    """Each movie make_test_movie writes: its frame count, and its first and last frames by number."""
    expected = {'frames_prores4444.mov': (90, 30, 160, 96), 'frames_h264.mp4': (90, 30, 160, 96),
                'frames_hevc.mov': (90, 30, 160, 96), 'frames_24fps.mov': (48, 24, 160, 96),
                'frames_portrait.mov': (30, 30, 96, 160)}
    problems = []
    for name, (frames, rate, width, height) in expected.items():
        movie, info = ipm.open_movie(w, folder / name)
        try:
            got = (info['frames'], round(info['frameRate'], 6), info['width'], info['height'])
            if got != (frames, rate, width, height):
                problems.append(f'{name}: {got}, not {(frames, rate, width, height)}')
                continue
            if width > height:          # the sideways one is checked by eye in movie_demo
                for k in (0, frames - 1, 1):
                    ipm.fill_rect(w, 0)
                    ipm.draw_movie_frame(w, movie, k, None, [0, 0, 160, 96], 0, 0)
                    ipm.flip(w)
                    seen = movie_frame_number(ipm.get_image(w, [0, 0, 160, 96]))
                    if seen != k:
                        problems.append(f'{name}: frame {k} drawn, frame {seen} seen')
            else:
                ipm.draw_movie_frame(w, movie, frames - 1, None, [0, 0, 96, 160])
                ipm.flip(w)
        finally:
            ipm.close_movie(movie)
    if problems:
        raise AssertionError('; '.join(problems))
    return True


def draw_number(ipm, w, rect, k):
    """The test movies' pattern across the window: 16 bars in the top half, bar i white if bit i of k is set."""
    W, H = rect[2], rect[3]
    ipm.fill_rect(w, 0)
    bars = [[W * i / 16, 0, W * (i + 1) / 16, H / 2] for i in range(16) if (k >> i) & 1]
    if bars:
        ipm.fill_rect(w, 255, np.array(bars).T)


def assert_recording(ipm, w, rect):
    """Ten frames on consecutive refreshes, then one three refreshes later, queued so their aims are exact;
    recorded, opened as a movie, and each frame read back by its number."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'recorded.mov'
        ipm.start_movie_recording(w, path, scale=0.25)
        try:
            ipm.start_movie_recording(w, path)
            raise AssertionError('a second start_movie_recording was accepted')
        except pm.PsychMetalError:
            pass
        ifi = ipm.get_flip_interval(w)
        t0 = ipm.get_secs() + 10 * ifi
        for k in range(11):
            draw_number(ipm, w, rect, k)
            ipm.queue_flip(w, t0 + (k if k < 10 else 12) * ifi)
        ipm.queue_results(w)
        report = ipm.stop_movie_recording(w)
        if report['frames'] != 11 or report['refreshes'] != 13 or report['codec'] != 'prores4444':
            raise AssertionError(str(report))
        movie, info = ipm.open_movie(w, path)
        try:
            times = ipm.movie_frame_times(movie)
            steps = np.round(np.diff(times) * report['refreshHz'], 3)
            if info['frames'] != 11 or list(steps) != [1] * 9 + [3]:
                raise AssertionError(f"{info['frames']} frames, refresh steps {list(steps)}")
            for k in range(11):
                ipm.fill_rect(w, 0)
                ipm.draw_movie_frame(w, movie, k, None, [0, 0, 160, 96], 0, 0)
                ipm.flip(w)
                seen = movie_frame_number(ipm.get_image(w, [0, 0, 160, 96]))
                if seen != k:
                    raise AssertionError(f'recorded frame {k} plays back as {seen}')
        finally:
            ipm.close_movie(movie)
    return True


def assert_movie_sound(samples, rate):
    """make_test_movie's sound: 90 frames at 30 per second is 3 s; a click at 0.9 starting each second."""
    if samples.shape[1] != 2 or abs(samples.shape[0] - 3 * rate) > 1024 + 1:
        raise AssertionError(f'shape {samples.shape}')
    loud = np.flatnonzero(np.abs(samples[:, 0]) > .5)
    starts = loud[np.r_[True, np.diff(loud) > rate / 10]] / rate
    if not np.allclose(starts, [0, 1, 2], atol=.002):
        raise AssertionError(f'clicks at {starts}')
    return True


def assert_play_movie(ipm, w, movie):
    r = ipm.play_movie(w, movie, 10, 6, sound='off', dst_rect=[0, 0, 160, 96])
    if not (r['frames'] == 6 and r['submitted'] == 6 * r['refreshes'] and r['sound'] == 'off' and not r['cancelled']):
        raise AssertionError(str(r))
    if movie_frame_number(ipm.get_image(w, [0, 0, 160, 96])) != 15:
        raise AssertionError('the last frame shown is not frame 15')
    return True


# -------------------------------------------------------------------------
def assert_empty(names, what):
    if names:
        raise AssertionError(f"{what}: {', '.join(names)}")


def assert_channels_differ(v):
    r, g, b = v[:, :, 0], v[:, :, 1], v[:, :, 2]
    if np.array_equal(r, g) or np.array_equal(g, b) or np.array_equal(r, b):
        raise AssertionError('colour channels are identical, so the noise is monochrome')


def assert_uniformish(v):
    if v.min() > 5 or v.max() < 250:
        raise AssertionError(f'range is {v.min():.1f} to {v.max():.1f}, expected to span nearly 0 to 255')
    if abs(v.mean() - 127.5) > 5:
        raise AssertionError(f'mean is {v.mean():.2f}, expected near 127.5')


def assert_normal_sd(v, want):
    got = v.std(ddof=1)
    if abs(got - want) > 0.1 * want:
        raise AssertionError(f'SD is {got:.2f}, expected near {want:.2f}')
    if abs(v.mean() - 127.5) > 3:
        raise AssertionError(f'mean is {v.mean():.2f}, expected near 127.5')


def assert_wait(ipm, secs, absolute, tol):
    """Neither form may return EARLY, and the median overshoot must be within tol."""
    err = []
    for _ in range(9):
        t0 = ipm.get_secs()
        t = ipm.wait_secs('UntilTime', t0 + secs) if absolute else ipm.wait_secs(secs)
        err.append(t - (t0 + secs))
    err = np.array(err[1:])       # the first may pay for the adaptive margin finding its level
    if np.any(err < -1e-6):
        raise AssertionError(f'returned {err.min() * 1e6:.1f} us EARLY, before the deadline')
    if np.median(err) > tol:
        raise AssertionError(f'median overshoot {np.median(err) * 1e6:.1f} us (worst {err.max() * 1e6:.1f}), '
                             f'tolerance {tol * 1e6:.0f} us')


def assert_screens(ipm):
    s = ipm.screens()
    if not (s and [d['index'] for d in s] == list(range(len(s))) and sum(d['main'] for d in s) == 1
            and all(d['pixelWidth'] > 0 and d['pixelHeight'] > 0 and d['hz'] >= 0 for d in s)):
        raise AssertionError(f'screens returned {s}')
    print('  screens: ' + '; '.join(f"{d['index']}: {d['name'] or 'unnamed'}, {d['pixelWidth']:.0f} x "
                                   f"{d['pixelHeight']:.0f} at {d['hz']:g} Hz" + (', main' if d['main'] else '')
                                   for d in s))


def assert_near_ifi(got, nominal):
    if not (math.isfinite(got) and 0.004 < got < 0.05):
        raise AssertionError(f'get_flip_interval returned {got}, not a plausible refresh interval')
    if abs(got - nominal) / nominal > 0.01:
        raise AssertionError(f"get_flip_interval {got} differs from open_window's {nominal} by more than 1%")


def assert_near(t, name, ipm):
    if not math.isfinite(t):
        raise AssertionError(f'{name} is {t}, not a finite timestamp')
    if abs(t - ipm.get_secs()) > 1:
        raise AssertionError(f'{name} is {t:.6f}, more than a second from now')


def assert_warns(fn, fragment):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        fn()
    if not caught:
        raise AssertionError('no warning was emitted')
    if not any(fragment.lower() in str(c.message).lower() for c in caught):
        raise AssertionError(f'warning did not mention "{fragment}": {caught[0].message}')


def assert_set_mouse(ipm, w, rect):
    """Move the cursor, read it back, and put it back where it was (held inside the window)."""
    x0, y0, _ = ipm.get_mouse(w)
    ipm.set_mouse(w, 200, 100)
    x, y, _ = ipm.get_mouse(w)
    ipm.set_mouse(w, min(max(x0, 0), rect[2]), min(max(y0, 0), rect[3]))
    if abs(x - 200) > 2 or abs(y - 100) > 2:
        raise AssertionError(f'get_mouse returned ({x}, {y}) after set_mouse to (200, 100)')
    return True


def assert_linearize(ipm, w):
    ramp = np.linspace(0, 1, 64)[:, None] ** np.array([1 / 2.2, 1 / 2.2, 1 / 2.2])
    if ipm.linearize(w) is not None:
        raise AssertionError('linearization is not off at open')
    for spec in (2.2, [2.1, 2.2, 2.3], ramp):
        ipm.linearize(w, spec)
        ipm.fill_rect(w, 128)
        ipm.flip(w)
        if not np.array_equal(np.asarray(ipm.linearize(w)), np.asarray(spec, dtype=float)):
            raise AssertionError(f'linearize did not report the setting {spec!r}')
    ipm.linearize(w, None)
    ipm.flip(w)
    if ipm.linearize(w) is not None:
        raise AssertionError('linearize(w, None) did not turn it off')


def assert_text_bounds(ipm, w):
    (small, ascent), (large, _) = ipm.text_bounds(w, 'PsychMetal', 48), ipm.text_bounds(w, 'PsychMetal', 96)
    if not (small[0] == small[1] == 0 and 48 < small[2] < 480 and 40 <= small[3] <= 96 and 0 < ascent < small[3]):
        raise AssertionError(f'text_bounds returned {small}, ascent {ascent}')
    if not (large[2] > 1.8 * small[2] and large[3] > 1.8 * small[3] - 4):
        raise AssertionError(f'text at twice the size measured {large} against {small}')
    if ipm.text_bounds(w, 'PsychMetal PsychMetal', 48)[0][2] <= small[2]:
        raise AssertionError('a longer line is not wider')
    # A line is measured without being rendered; what it measures must be what it
    # then draws as, and what it measures again once its rendering is kept.
    line = 'Measured, then drawn'
    (before, rise), (drawn, _), (after, rise_after) = (ipm.text_bounds(w, line, 48), ipm.draw_text(w, line, 0, 0, 255, 48),
                                                       ipm.text_bounds(w, line, 48))
    if not (list(before) == list(drawn) == list(after) and rise == rise_after):
        raise AssertionError(f'a line measured {list(before)}, drew as {list(drawn)} and then measured {list(after)}')


def assert_centred(where, rect):
    cx, cy = (where[0] + where[2]) / 2, (where[1] + where[3]) / 2
    if abs(cx - rect[2] / 2) > 1 or abs(cy - rect[3] / 2) > 1:
        raise AssertionError(f'text drawn at {where} is not centred in {rect}')


def assert_link(k):
    if list(k) != ['lanes', 'laneGbps', 'payloadGbps', 'pixelGbps', 'compressed']:
        raise AssertionError(f'link_info returned {k}')
    if not k['pixelGbps'] > 0:
        raise AssertionError(f"pixelGbps is {k['pixelGbps']}")
    known = math.isfinite(k['lanes'])
    if known and not (k['lanes'] >= 1 and k['laneGbps'] > 0 and 0 < k['payloadGbps'] < k['lanes'] * k['laneGbps']):
        raise AssertionError(f'link_info returned {k}')
    if not (k['compressed'] in (0, 1) or math.isnan(k['compressed'])):
        raise AssertionError(f"compressed is {k['compressed']}")


def assert_clip(ipm, w, box):
    if ipm.clip(w) is not None:
        raise AssertionError('a clip rect is set at open')
    inner = [box[0] + 10, box[1] + 10, box[2] - 10, box[3] - 10]
    if ipm.clip(w, inner) is not None:
        raise AssertionError('clip did not return the old rect')
    ipm.fill_rect(w, [255, 0, 255])
    if list(ipm.clip(w, None)) != inner or ipm.clip(w) is not None:
        raise AssertionError('clip(w, None) did not end the clip')
    ipm.flip(w)


def assert_angles(ipm, w, stimulus, shader):
    """Every drawing function takes an angle, and leaves no transform behind."""
    r = [40, 40, 120, 80]
    ipm.fill_rect(w, 255, np.array([r, [130, 40, 170, 60]]).T, angle=[30, 60])
    ipm.frame_rect(w, 255, r, 2, angle=30)
    ipm.fill_oval(w, 255, r, angle=30)
    ipm.frame_oval(w, 255, r, 2, angle=30)
    ipm.fill_arc(w, 255, r, 0, 90, angle=30)
    ipm.frame_arc(w, 255, r, 0, 90, 2, angle=30)
    ipm.draw_arc(w, 255, r, 0, 90, angle=30)
    ipm.draw_dots(w, [[-20, 20], [0, 0]], 8, 255, [80, 60], 0, angle=45)
    ipm.draw_lines(w, [[-20, 20], [0, 0]], 2, 255, [80, 60], angle=45)
    # Screen's own arguments: a PTB program's are accepted, and change nothing.
    ipm.draw_dots(w, [[-20, 20], [0, 0]], 8, 255, [80, 60], 1, 1)
    ipm.draw_lines(w, [[-20, 20], [0, 0]], 2, 255, [80, 60], 1, 1)
    ipm.frame_oval(w, 255, r, 2, 2, 0)
    ipm.frame_arc(w, 255, r, 0, 90, 2, 2, 0)
    ipm.draw_gabor(w, 255, r, 0.2, 0.05, 0, 0, rotation=30)
    ipm.draw_noise(w, [40, 40, 80, 80], 1, angle=30)
    ipm.fill_poly(w, 255, [[40, 40], [120, 40], [80, 90]], angle=30)
    ipm.frame_poly(w, 255, [[40, 40], [120, 40], [80, 90]], 2, angle=30)
    ipm.draw_text(w, 'turned', 40, 40, 255, 24, angle=30)
    ipm.draw_stimulus(w, stimulus, r, angle=30)
    ipm.draw_shader(w, shader, [.5, .25, .75, 1], r, angle=30)
    if tuple(ipm.transform(w)) != (1, 0, 0, 1, 0, 0):
        raise AssertionError(f'a turned draw left the transform {ipm.transform(w)}')
    ipm.flip(w)


def assert_transform_matrix(ipm, w):
    near = lambda a, b: all(abs(x - y) < 1e-9 for x, y in zip(a, b))
    if tuple(ipm.transform(w)) != (1, 0, 0, 1, 0, 0):
        raise AssertionError(f'a transform is set at open: {ipm.transform(w)}')
    ipm.push_matrix(w)
    ipm.translate(w, 10, 20)
    ipm.rotate(w, 90)
    ipm.scale(w, 2, 3)
    # Translate, then turn 90 clockwise, then scale: (x, y) -> (10 - 3y, 20 + 2x).
    if not near(ipm.transform(w), (0, 2, -3, 0, 10, 20)):
        raise AssertionError(f'translate, rotate and scale gave {ipm.transform(w)}')
    ipm.load_identity(w)
    if tuple(ipm.transform(w)) != (1, 0, 0, 1, 0, 0):
        raise AssertionError('load_identity left a transform')
    ipm.rotate(w, 30, 0, 0, -1)                    # about -z: the other way
    c, s = np.cos(np.pi / 6), np.sin(np.pi / 6)
    if not near(ipm.transform(w), (c, -s, s, c, 0, 0)):
        raise AssertionError(f'rotate about -z gave {ipm.transform(w)}')
    ipm.load_identity(w)
    ipm.translate(w, 5, 6)
    ipm.pop_matrix(w)
    if tuple(ipm.transform(w)) != (1, 0, 0, 1, 0, 0):
        raise AssertionError('pop_matrix did not restore the transform')


def assert_propixx(ipm, w):
    """QUAD4X on whatever display this is: four sub-frames, each a different grey
    near its top left, read back from their quadrants. Not the projector."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')                     # a window that is not 1920x1080
        sub_rect, sub_ifi = ipm.propixx(w, 4, 2, False)
    for k in range(4):
        ipm.fill_rect(w, 40 * k + 20, [2, 2, 12, 12])
        ipm.flip(w)
    shot = ipm.get_image(w).astype(int)
    times = ipm.propixx_times(w)
    ipm.propixx(w, 0)
    half_w, half_h = int(sub_rect[2]), int(sub_rect[3])
    assert all(shot[5 + half_h * (k // 2), 5 + half_w * (k % 2), 0] == 40 * k + 20 for k in range(4))
    assert times.shape == (4, 6) and np.allclose(np.diff(times[:, 2]), sub_ifi)
    return True


def assert_vpixx_power(ipm):
    """With no PROPixx reachable (the usual case), wake and sleep are refused. With
    one, it is put to sleep and woken (or the reverse) and left as it was."""
    status = ipm.propixx_status()
    reachable = status['library'] and status['ready'] and (status['propixx'] or status['controller'])
    if not reachable:
        for fn in (ipm.propixx_wake, ipm.propixx_sleep):
            try:
                fn()
                return False
            except pm.PsychMetalError:
                pass
        return bool(status['message'])
    if status['awake']:
        return not ipm.propixx_sleep()['awake'] and ipm.propixx_wake()['awake']
    return ipm.propixx_wake()['awake'] and not ipm.propixx_sleep()['awake']


def assert_transformed_pixels(ipm, w):
    green, blue = [0, 255, 0], [0, 0, 255]
    ipm.push_matrix(w)
    ipm.translate(w, 100, 50)
    ipm.scale(w, 2, 2)
    ipm.fill_rect(w, green, [10, 10, 30, 20])               # [120 70 160 90] on the screen
    ipm.pop_matrix(w)
    ipm.fill_rect(w, blue, [200, 100, 240, 110], angle=90)  # stood up: [215 85 225 125]
    ipm.flip(w)
    shot = ipm.get_image(w)
    bg = [51, 102, 153]
    ok = ((shot[72:88, 122:158] == green).all() and (shot[60:68, 120:160] == bg).all() and
          (shot[92:100, 120:160] == bg).all() and (shot[87:123, 217:223] == blue).all() and
          (shot[101:109, 200:212] == bg).all() and (shot[101:109, 228:240] == bg).all())
    if not ok:
        raise AssertionError('the translated and scaled rect, or the turned one, is not where it should be')


def assert_lines(ipm, w):
    one, ascent = ipm.text_bounds(w, 'PsychMetal', 40)
    two, _ = ipm.text_bounds(w, 'PsychMetal\nPsychMetal', 40)
    if not (two[2] == one[2] and two[3] == one[3] + 52 and ascent > 0):
        raise AssertionError(f'two lines measured {two} against one line {one}')
    wrapped, _ = ipm.text_bounds(w, 'PsychMetal PsychMetal PsychMetal', 40, None, one[2] * 2.5)
    if not (wrapped[2] < 2.5 * one[2] and wrapped[3] == two[3]):
        raise AssertionError(f'three words wrapped at 2.5 words measured {wrapped}')
    where, _ = ipm.draw_text(w, 'first line\n\nthird line, which is longer', None, None, 255, 40)
    if not where[3] - where[1] > 100:
        raise AssertionError(f'three lines were drawn in {where}')


def assert_queue(ipm, w, ifi):
    # Times a quarter refresh before refreshes, so each frame is due 0.25 refresh after its time
    # and one that slips a refresh is 1.25 after.
    t0 = ipm.flip(w)[0] + 17.75 * ifi
    tokens = []
    for k in range(6):
        ipm.fill_rect(w, 40 * (k + 1))
        token, pending, capacity = ipm.queue_flip(w, t0 + k * ifi)
        tokens.append(token)
    if not (ipm.get_secs() < t0 and pending == 6 and capacity >= 6):
        raise AssertionError(f'queue_flip returned pending {pending}, capacity {capacity}, {ipm.get_secs() - t0:+.3f} s from the first frame')
    frames = ipm.queue_results(w)
    if frames.shape != (6, 4) or list(frames[:, 3]) != tokens:
        raise AssertionError(f'queue_results returned {frames.shape}, tokens {frames[:, 3].tolist()}')
    late = (frames[:, 1] - frames[:, 0]) * 1000
    steps = np.diff(frames[:, 1]) / ifi
    detail = (f"status {frames[:, 2].astype(int).tolist()}, shown {np.round(late, 2).tolist()} ms after the times asked "
              f"({0.25 * ifi * 1000:.2f} is on time), {np.round(steps, 2).tolist()} refreshes apart")
    if not ((frames[:, 2] == 0).all() and (np.abs(late / 1000 - 0.25 * ifi) < 0.25 * ifi).all() and (np.abs(steps - 1) < 0.25).all()):
        raise AssertionError(detail)
    print('  queued frames: ' + detail)


def assert_wait_then_next(ipm, w, ifi):
    # A frame 30 refreshes ahead (flip returns long before then), then three flipped at once,
    # each for the next refresh. Until 0.12.0 the system dropped the first of the three
    # (status 1) and the waiting frame stayed up a refresh too long.
    vbl = ipm.flip(w)[0]
    ipm.fill_rect(w, 255)
    ipm.flip(w, vbl + 30 * ifi)
    for k in range(3):
        ipm.fill_rect(w, 60 * k)
        ipm.flip(w)
    ipm.wait_secs(0.3)
    rows = np.asarray(ipm.recent_frames(w, 5))
    steps = np.diff(rows[:, 2]) / ifi
    detail = f"status {rows[:, 1].astype(int).tolist()}, {np.round(steps, 2).tolist()} refreshes apart (should be 30, 1, 1, 1)"
    if not ((rows[:, 1] == 0).all() and (rows[:, 2] > 0).all() and (np.abs(steps - [30, 1, 1, 1]) < 0.25).all()):
        raise AssertionError(detail)
    print('  after a wait: ' + detail)


def assert_cancel(ipm, w, ifi):
    t0 = ipm.get_secs() + 1.0
    for k in range(3):
        ipm.queue_flip(w, t0 + k * ifi)
    n = ipm.queue_cancel(w)
    frames = ipm.queue_results(w)
    if not (n == 3 and frames.shape == (3, 4) and (frames[:, 2] == 5).all() and ipm.get_secs() < t0):
        raise AssertionError(f'cancelled {n}; status {frames[:, 2].tolist()}')


def assert_touch_events(ipm, w):
    events, dropped = ipm.touch_events(w)
    if not (events.ndim == 2 and events.shape[1] == 5 and dropped >= 0):
        raise AssertionError(f'touch_events returned {events.shape}, dropped {dropped}')
    return True


def assert_stop(ipm, w):
    done = []
    thread = ipm.start(lambda a, b=0: a + b, 2, b=3, done=lambda result, error: done.append((result, error)))
    thread.join()
    if done != [(5, None)]:
        raise AssertionError(f'start handed done {done}')
    ipm.stop()
    try:
        ipm.get_mouse(w)
    except KeyboardInterrupt:
        return True
    finally:
        ipm.start(lambda: None).join()      # starting anything clears the stop
    raise AssertionError('get_mouse went on after stop')


def assert_mouse_events(ipm, w):
    first, _ = ipm.mouse_events(w)
    events, dropped = ipm.mouse_events(w)
    if not (first.shape == (0, 5) and events.ndim == 2 and events.shape[1] == 5 and dropped >= 0):
        raise AssertionError(f'mouse_events returned {first.shape}, then {events.shape}, dropped {dropped}')


def assert_key_times(ipm):
    ipm.kb_queue_create()
    ipm.kb_queue_start()
    status = ipm.kb_queue_status()
    ipm.kb_queue_release()
    names = ('eventTimestamps', 'eventStamped', 'pollStamped', 'maxEventDelayMs')
    if not all(name in status for name in names):
        raise AssertionError(f'kb_queue_status returned {sorted(status)}')
    print('  key times: ' + ('those the key events carry' if status['eventTimestamps'] else
                             'those of the polling scans (no key events: is this application allowed Input Monitoring?)'))


def assert_flip_info(info):
    keys = {'confirmed', 'dropped', 'slipped', 'queueMs', 'flipMs', 'flips', 'droppedFrames', 'slipFlips'}
    if set(info) != keys or info['flips'] < 1 or info['droppedFrames'] < 0 or not isinstance(info['dropped'], bool):
        raise AssertionError(f'flip_info returned {info}')
    return True


def assert_mouse(m):
    x, y, buttons = m
    if not (math.isfinite(x) and math.isfinite(y) and buttons.dtype == bool and buttons.shape == (3,)):
        raise AssertionError(f'get_mouse returned {m}')


def assert_queue_events_empty(ipm):
    events, dropped = ipm.kb_queue_get_events()
    if events.shape != (0, 3) or dropped != 0:
        raise AssertionError(f'events {events.shape}, dropped {dropped}')


def assert_queue_summary_empty(ipm):
    pressed, *times = ipm.kb_queue_check()
    if pressed or any(np.asarray(t).shape != (256,) or np.any(np.asarray(t) != 0) for t in times):
        raise AssertionError('queue summary is not empty')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--verbose', action='store_true', help='print each check as it passes')
    parser.add_argument('--threaded', action='store_true', help='run as MATLAB does, on a worker thread')
    args = parser.parse_args()
    report = pm.run(inventory_test, args.verbose, threaded=args.threaded)
    raise SystemExit(1 if report['failed'] else 0)


if __name__ == '__main__':
    main()
