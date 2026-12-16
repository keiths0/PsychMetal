function report = PsychMetalCheckerboardDemo(seconds, options)
% PsychMetalCheckerboardDemo  A circular checkerboard of black and white checks that
% turns, expands and reverses contrast: wedges around the centre, rings out from it.
%
%   PsychMetalCheckerboardDemo                % 30 s; Escape or a click ends it
%   PsychMetalCheckerboardDemo(60, struct('rotation', 0, 'expansion', 0, 'flicker', 8))
%   PsychMetalCheckerboardDemo(30, struct('wedges', 24, 'rings', 12, 'spacing', 'linear'))
%
% Python: python3 checkerboard_demo.py [seconds] [--rotation ...], the same names.
%
% Options, all optional:
%   wedges     around the circle, even (default 16)
%   rings      from the inner to the outer radius, each one check deep (default 8)
%   spacing    'log' (default): every ring the same factor wider than the one inside
%              it, as receptive fields and cortical magnification scale with
%              eccentricity; 'linear': equally wide
%   inner      inner radius, a fraction of the outer. Default for 'log': square
%              checks (a ring's log width equals a wedge's angle); for 'linear', 0
%   rotation   seconds per turn, clockwise; negative counterclockwise; 0 still (3)
%   expansion  seconds for the rings to move out two rings, one black and one white;
%              negative contracts; 0 still (2). Rings come in at the centre and
%              leave at the edge without a seam; with log spacing they widen as
%              they go, and with the rotation each check spirals
%   flicker    square-wave contrast reversal, full cycles per second; 0 none (4).
%              Each polarity is held for the whole number of refreshes nearest half
%              a cycle (at 60 Hz, 4 Hz is 8 each way, 3.75 Hz); the rate shown is
%              printed and returned
% Turn, expansion and polarity are set for the refresh each frame is for, counted
% from the start, so a dropped frame does not shift the frames after it. The checks
% are computed per pixel by python/checkerboard-demo.metal (shared with Python and
% the phone) and turned by DrawShader's angle.
%
% SPDX-License-Identifier: MIT
if nargin < 1 || isempty(seconds), seconds = 30; end
if nargin < 2 || isempty(options), options = struct(); end
if ~(isscalar(seconds) && seconds > 0), error('seconds must be positive.'); end
if ~(isstruct(options) && isscalar(options)), error('options must be a struct.'); end
o = struct('rotation', 3, 'expansion', 2, 'flicker', 4, 'wedges', 16, 'rings', 8, 'spacing', 'log', 'inner', []);
names = fieldnames(options);
for k = 1:numel(names)
    if ~isfield(o, names{k}), error('Unknown option %s.', names{k}); end
    o.(names{k}) = options.(names{k});
end
if ~(isscalar(o.rotation) && isfinite(o.rotation)), error('rotation must be finite seconds (0: still).'); end
if ~(isscalar(o.expansion) && isfinite(o.expansion)), error('expansion must be finite seconds (0: still).'); end
if ~(isscalar(o.flicker) && isfinite(o.flicker) && o.flicker >= 0), error('flicker must be 0 or more cycles per second.'); end
if ~(isscalar(o.wedges) && o.wedges >= 2 && mod(o.wedges, 2) == 0), error('wedges must be even, 2 or more.'); end
if ~(isscalar(o.rings) && o.rings >= 1 && o.rings == fix(o.rings)), error('rings must be a whole number, 1 or more.'); end
if ~(ischar(o.spacing) && any(strcmp(o.spacing, {'log', 'linear'}))), error('spacing must be ''log'' or ''linear''.'); end
logarithmic = strcmp(o.spacing, 'log');
if ~(isempty(o.inner) || (isscalar(o.inner) && o.inner >= 0 && o.inner < 1 && ~(logarithmic && o.inner == 0)))
    error('inner must be at least 0 and less than 1 (more than 0 for log spacing).');
end
source = fileread(fullfile(fileparts(mfilename('fullpath')), 'python', 'checkerboard-demo.metal'));
[w, rect, ifi] = PsychMetal('OpenWindow', [], 128);       % mid-grey, the checks' mean
guard = onCleanup(@() closeWindow(w)); %#ok<NASGU>
area = safeArea(w, rect);
cx = (area(1) + area(3)) / 2; cy = (area(2) + area(4)) / 2;
R = .48 * min(area(3) - area(1), area(4) - area(2));
if isempty(o.inner)
    if logarithmic, r0 = R / exp(2 * pi * o.rings / o.wedges); else, r0 = 0; end
else
    r0 = o.inner * R;
end
shader = PsychMetal('CreateShader', w, source);
patch = [cx - R, cy - R, cx + R, cy + R];
dot = max(3, .012 * R);
holdRefreshes = 0; flickerHz = 0;
if o.flicker > 0, holdRefreshes = max(1, round(1 / (2 * o.flicker * ifi))); flickerHz = 1 / (2 * holdRefreshes * ifi); end
fprintf('%d wedges and %d rings, %s spacing, from %.0f to %.0f pixels', o.wedges, o.rings, o.spacing, r0, R);
if logarithmic, fprintf(', each ring %.3f times as wide as the one inside it', exp(log(R / r0) / o.rings)); else, fprintf(', equally wide'); end
directions = {'counterclockwise', 'clockwise'};
if o.rotation, fprintf('; one turn every %g s %s', abs(o.rotation), directions{1 + (o.rotation > 0)}); else, fprintf('; not turning'); end
ways = {'contracting', 'expanding'};
if o.expansion, fprintf('; rings %s by two every %g s', ways{1 + (o.expansion > 0)}, abs(o.expansion)); else, fprintf('; rings still'); end
if holdRefreshes, fprintf('; contrast reversing at %.3f Hz (%d refreshes each way).\n', flickerHz, holdRefreshes); else, fprintf('; no flicker.\n'); end
PsychMetal('HideCursor');
escape = PsychMetal('KbName', 'ESCAPE');
began = PsychMetal('Flip', w); vbl = began;
frames = 0;
while vbl - began < seconds
    [~, ~, keys] = PsychMetal('KbCheck');
    [~, ~, buttons] = PsychMetal('GetMouse', w);
    if keys(escape) || any(buttons), break; end
    refresh = round((vbl - began) / ifi) + 1;              % the refresh this frame is for, from the start
    shown = refresh * ifi;
    turn = 0; if o.rotation, turn = 360 * mod(shown / o.rotation, 1); end
    outward = 0; if o.expansion, outward = 2 * mod(shown / o.expansion, 1); end
    polarity = 1; if holdRefreshes && mod(floor(refresh / holdRefreshes), 2), polarity = -1; end
    PsychMetal('DrawShader', w, shader, [r0 R o.wedges o.rings polarity outward double(logarithmic)], patch, [], [], turn);
    PsychMetal('FillOval', w, [255 0 0], [cx - dot, cy - dot, cx + dot, cy + dot]);   % fixation
    vbl = PsychMetal('Flip', w);
    frames = frames + 1;
end
info = PsychMetal('FlipInfo', w);
fprintf('%d frames at %.1f Hz; %d reported dropped.\n', frames, 1 / ifi, info.droppedFrames);
report = struct('frames', frames, 'dropped', info.droppedFrames, 'flickerHz', flickerHz, 'inner', r0, 'outer', R);
end

function area = safeArea(w, rect)
% The window less the screen's safe-area insets (a phone's camera housing and
% rounded corners; nothing on most Mac displays), in the window's pixels.
d = PsychMetal('Diagnostic', w);
scale = 1; insets = [0 0 0 0];
if isfield(d.summary, 'backingScaleFactor') && d.summary.backingScaleFactor > 0, scale = d.summary.backingScaleFactor; end
if isfield(d.summary, 'screenSafeAreaInsets') && numel(d.summary.screenSafeAreaInsets) == 4 && ...
    all(isfinite(d.summary.screenSafeAreaInsets)) && all(d.summary.screenSafeAreaInsets >= 0)
  insets = double(d.summary.screenSafeAreaInsets(:)') * scale;   % top, left, bottom, right
end
area = [rect(1) + insets(2), rect(2) + insets(1), rect(3) - insets(4), rect(4) - insets(3)];
end

function closeWindow(w)
try, PsychMetal('ShowCursor'); catch, end
try, PsychMetal('Close', w); catch, end
end
