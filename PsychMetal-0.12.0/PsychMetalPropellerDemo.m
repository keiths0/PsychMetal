function report = PsychMetalPropellerDemo(seconds, options)
% PsychMetalPropellerDemo  Propellers turning at the same speed, each redrawn at a
% different rate, on a VPixx PROPixx in a fast mode: 1440, 720, 480, 240, 120 and
% 60 Hz side by side.
%
%   PsychMetalPropellerDemo                          % QUAD12X, 20 s; Escape or a click ends it
%   PsychMetalPropellerDemo(20, struct('mode', 4))   % QUAD4X: 480, 240, 120 and 60 Hz, in colour
%   PsychMetalPropellerDemo(20, struct('speed', 8, 'blades', 3))
%   PsychMetalPropellerDemo(20, struct('screen', 1, 'delay', 2, 'sequencer', false))
%
% Python: python3 propeller_demo.py [seconds] [--mode ...], the same names.
%
% Options, all optional:
%   mode       12 (default): QUAD12X, 1440 Hz, grey; 4: QUAD4X, 480 Hz
%   speed      turns per second, clockwise; negative counterclockwise (5)
%   blades     on each propeller, 1 to 8 (2)
%   screen     the projector's screen number (default: the last display)
%   delay      the projector's latency in refreshes, for the onsets reported (2;
%              not measured here)
%   sequencer  'auto' (default): set the projector's mode through VPixx's Datapixx
%              MEX if it is on the path; true: require that; false: leave it
%
% Every propeller turns at the same speed. The fastest is redrawn every sub-frame;
% each of the others holds its position for a whole number of sub-frames, so it is
% redrawn at the rate on its label. Fixate the dot in the middle. Where the rate is
% high the blades smear into a continuous blur; where it is low you see a few
% separate blades at once. At 5 turns per second a blade's tip moves 2 pixels a
% sub-frame, less than the blade is wide; at 720 Hz 4, just more; at 480 Hz 6.
% Whether you can see 1440 and 720 Hz apart is the question the demo asks.
% Angles are set from the sub-frame's number, counted from the start, so a dropped
% frame does not shift what comes after it. On a display other than the projector
% you see the four quadrants of the packed frame. report.times is ProPixxTimes.
%
% SPDX-License-Identifier: MIT
if nargin < 1 || isempty(seconds), seconds = 20; end
if nargin < 2 || isempty(options), options = struct(); end
if ~(isscalar(seconds) && seconds > 0), error('seconds must be positive.'); end
if ~(isstruct(options) && isscalar(options)), error('options must be a struct.'); end
o = struct('mode', 12, 'speed', 5, 'blades', 2, 'screen', [], 'delay', 2, 'sequencer', 'auto');
names = fieldnames(options);
for k = 1:numel(names)
 if ~isfield(o, names{k}), error('Unknown option %s.', names{k}); end
 o.(names{k}) = options.(names{k});
end
if ~(isscalar(o.mode) && any(o.mode == [4 12])), error('mode must be 4 (QUAD4X, 480 Hz) or 12 (QUAD12X, 1440 Hz).'); end
if ~(isscalar(o.speed) && isfinite(o.speed) && o.speed ~= 0), error(...
    'speed must be finite turns per second, not 0; negative turns counterclockwise.'); end
if ~(isscalar(o.blades) && o.blades == round(o.blades) && o.blades >= 1 && o.blades <= 8), error(...
    'blades must be a whole number from 1 to 8.'); end
n = o.mode;
w = PsychMetal('OpenWindow', o.screen, 0);
closeWindow = onCleanup(@() shutDown(w));
[subRect, subIfi] = PsychMetal('ProPixx', w, n, o.delay, o.sequencer);
rate = round(1 / subIfi);                     % sub-frames per second, 1440 at 120 Hz
if n == 12, holds = [1 2 3 6 12 24]; else, holds = [1 2 4 8]; end
rates = rate ./ holds;
width = subRect(3); height = subRect(4);
cellW = width / 3; cellH = height / 2;
radius = 0.36 * min(cellW, cellH);
bar = max(3, 0.04 * radius);                  % thin: at 720 Hz a tip moves more than its width
k = 0:numel(holds)-1;
cx = (mod(k, 3) + 0.5) * cellW; cy = (floor(k / 3) + 0.45) * cellH;
% The labels, the hubs and the fixation dot do not change: drawn once, into a
% texture, so a sub-frame takes three calls: the blades, the texture, Flip.
labels = PsychMetal('OpenOffscreenWindow', w, [0 0 0 0], subRect);
textSize = round(0.075 * cellH);
for j = 1:numel(holds)
 label = sprintf('%g Hz', rates(j));
 box = PsychMetal('TextBounds', w, label, textSize);
 PsychMetal('DrawText', labels, label, cx(j) - box(3) / 2, cy(j) + radius + 0.06 * cellH, 170, textSize);
end
dot = max(2, 0.006 * width);
PsychMetal('FillOval', labels, [255 0 0], [width/2 - dot, height/2 - dot, width/2 + dot, height/2 + dot]);
PsychMetal('FillOval', labels, 255, [cx - bar; cy - bar; cx + bar; cy + bar]);
if n == 12, program = 'QUAD12X'; else, program = 'QUAD4X'; end
direction = 'clockwise'; if o.speed < 0, direction = 'counterclockwise'; end
fprintf(['PROPixx %s: %d sub-frames per second. %d blade(s), %g turns per second %s; ' ...
    'redrawn at %s Hz.\n'], program, rate, o.blades, abs(o.speed), direction, ...
    strjoin(arrayfun(@(r) sprintf('%g', r), rates, 'UniformOutput', false), ', '));
PsychMetal('HideCursor');
escape = PsychMetal('KbName', 'ESCAPE');
blade = 360 * (0:o.blades-1) / o.blades;
began = PsychMetal('GetSecs');
subFrame = 0;
while PsychMetal('GetSecs') - began < seconds
 if mod(subFrame, n) == 0                     % check input once a frame, not every sub-frame
  [~, ~, buttons] = PsychMetal('GetMouse', w);
  [~, ~, keys] = PsychMetal('KbCheck');
  if keys(escape) || any(buttons), break; end
 end
 shown = floor(subFrame ./ holds) .* holds / rate;          % the time of the sub-frame each one repeats
 turn = 360 * o.speed * shown;                               % one per propeller
 angles = reshape(turn' * ones(1, o.blades) + ones(numel(holds), 1) * blade, 1, []);
 centreX = reshape(cx' * ones(1, o.blades), 1, []); centreY = reshape(cy' * ones(1, o.blades), 1, []);
 mx = centreX + radius / 2 * cosd(angles); my = centreY + radius / 2 * sind(angles);   % a blade from the hub out
 PsychMetal('FillRect', w, 255, [mx - radius / 2; my - bar / 2; mx + radius / 2; my + bar / 2], [], angles);
 PsychMetal('DrawTexture', w, labels);
 PsychMetal('Flip', w);
 subFrame = subFrame + 1;
end
times = PsychMetal('ProPixxTimes', w);
PsychMetal('ProPixx', w, 0);
frames = floor(size(times, 1) / n);
dropped = sum(times(:, 4) == 1);
% A frame sent a refresh or more late leaves the one before it on the screen: all
% of its sub-frames are shown again.
late = sum(diff(times(1:n:end, 5)) > 1.5 * n * subIfi);
fprintf(['%d frames of %d sub-frames (%d sub-frames); %d sub-frames in frames reported dropped; ' ...
    '%d frames late, each repeating the %d sub-frames before it.\n'], frames, n, size(times, 1), dropped, late, n);
report = struct('frames', frames, 'subFrames', size(times, 1), 'dropped', dropped, 'late', late, ...
    'rates', rates, 'times', times);
end

function shutDown(w)
try, PsychMetal('ShowCursor'); catch, end
try, PsychMetal('Close', w); catch, end
end
