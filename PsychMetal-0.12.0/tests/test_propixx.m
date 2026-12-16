function test_propixx()
% test_propixx  The PROPixx fast modes through PsychMetal.m, the MEX front end and
% the scripted engine, whose software renderer reads back the packed frame. The
% same checks as tests/test_propixx.py, counted from 1 as MATLAB counts.
% SPDX-License-Identifier: MIT
checks = 0;
corners = [0 0; 960 0; 0 540; 960 540];
for n = [4 12]
 w = opened([30 30 30], true);
 [subRect, subIfi] = PsychMetal('ProPixx', w, n, [], false);
 ifi = PsychMetal('GetFlipInterval', w);
 ok(isequal(subRect, [0 0 960 540]) && isequal(PsychMetal('Rect', w), [0 0 960 540]), 'the window is a sub-frame');
 ok(abs(subIfi * n - ifi) < 1e-12, 'the sub-frame period');
 for k = 1:n
  PsychMetal('FillRect', w, 10 + 20 * (k - 1), [10 10 60 60]);
  PsychMetal('Flip', w);
 end
 img = double(PsychMetal('GetImage', w));
 for k = 1:n
  c = corners(mod(k - 1, 4) + 1, :);
  if n == 4, ch = 1:3; else, ch = floor((k - 1) / 4) + 1; end
  ok(all(img(c(2) + 31, c(1) + 31, ch) == 10 + 20 * (k - 1)), sprintf('%dx: sub-frame %d in its quadrant and channel', n, k));
  ok(all(img(c(2) + 201, c(1) + 201, ch) == 30), sprintf('%dx: sub-frame %d starts as the background', n, k));
 end
 PsychMetal('Close', w);
end

w = opened([0 0 0], true);
PsychMetal('ProPixx', w, 4, [], false);
PsychMetal('Translate', w, 100, 50);
PsychMetal('FillRect', w, 200, [0 0 20 20]);
PsychMetal('Flip', w);
ok(isequal(PsychMetal('Transform', w), [1 0 0 1 100 50]), 'the transform carries to the next sub-frame');
PsychMetal('LoadIdentity', w);
PsychMetal('Clip', w, [0 0 300 300]);
PsychMetal('BlendFunction', w, 'add');
PsychMetal('FillRect', w, 40, [0 0 20 20]);
PsychMetal('FillRect', w, 40, [0 0 20 20]);
PsychMetal('Flip', w);
ok(~isempty(PsychMetal('Clip', w)) && strcmp(PsychMetal('BlendFunction', w), 'add'), 'clip and blend kept across a sub-frame flip');
PsychMetal('BackgroundColor', w, [90 90 90]);
PsychMetal('FillRect', w, 40, [500 0 520 20]);
PsychMetal('Flip', w);
PsychMetal('Clip', w, []);
PsychMetal('BlendFunction', w, 'alpha');
PsychMetal('Flip', w);
img = double(PsychMetal('GetImage', w));
ok(img(61, 111, 1) == 200 && img(6, 6, 1) == 0, 'sub-frame 1: through the transform');
ok(img(6, 966, 1) == 80, 'sub-frame 2: additive');
ok(img(546, 511, 1) == 0 && img(841, 401, 1) == 0, 'sub-frame 3: clipped, the old background');
ok(img(546, 966, 1) == 90, 'sub-frame 4: the new background');
ok(isempty(PsychMetal('Clip', w)) && strcmp(PsychMetal('BlendFunction', w), 'alpha'), 'state after packing');
PsychMetal('Close', w);

w = opened([0 0 0], false);
PsychMetal('ProPixx', w, 12, 1.5, false);
ifi = PsychMetal('GetFlipInterval', w);
out = zeros(24, 5);
for j = 1:24, [out(j, 1), out(j, 2), out(j, 3), out(j, 4), out(j, 5)] = PsychMetal('Flip', w); end
t = PsychMetal('ProPixxTimes', w);
ok(isequal(size(t), [24 6]) && isequal(t(:, 1), [ones(12, 1); 2 * ones(12, 1)]) && isequal(t(:, 2), [1:12 1:12]'), ...
    'ProPixxTimes: a row per sub-frame, from 1');
ok(max(abs(t(:, 3) - t(:, 5) - (1.5 * ifi + (t(:, 2) - 1) * ifi / 12))) < 1e-9, 'onset = vbl + delay + sub-frames');
ok(max(abs(diff(t(:, 3)) - ifi / 12)) < 1e-9, 'onsets step by a sub-frame across frames');
ok(abs(out(12, 2) - t(12, 3)) < 1e-9 && all(all(out(1:11, 4:5) == 0)), 'Flip''s times');
target = PsychMetal('GetSecs') + 0.1;
for k = 1:12
 if k == 6, PsychMetal('Flip', w, target); else, PsychMetal('Flip', w); end
end
t = PsychMetal('ProPixxTimes', w);
ok(t(30, 3) >= target - 1e-9 && t(30, 3) < target + ifi, 'when: sub-frame 6''s onset at or after it');
PsychMetal('ProPixx', w, 0);
ok(isequal(PsychMetal('Rect', w), [0 0 1920 1080]) && isequal(size(PsychMetal('ProPixxTimes', w)), [36 6]), 'off');
refused(@() PsychMetal('ProPixx', w, 8), 'rate must be 0');
refused(@() PsychMetal('ProPixx', w, 4, -1), 'delay');
refused(@() PsychMetal('ProPixx', w, 4, [], 'yes'), 'sequencer');
PsychMetal('ProPixx', w, 4, [], false);
refused(@() PsychMetal('ProPixx', w, 12), 'on already');
refused(@() PsychMetal('QueueFlip', w, PsychMetal('GetSecs') + 1), 'not available in the ProPixx mode');
[woff, r] = PsychMetal('OpenOffscreenWindow', w);
ok(isequal(r, [0 0 960 540]), 'an offscreen window defaults to a sub-frame');
PsychMetal('FillRect', woff, 255);
PsychMetal('DrawTexture', w, woff);
PsychMetal('Flip', w);
PsychMetal('ProPixx', w, 0);
lastwarn('');
evalc('PsychMetal(''ProPixx'', w, 12);');
[said, id] = lastwarn();
ok(strcmp(id, 'PsychMetal:ProPixxSequencer') && ~isempty(strfind(said, 'Set it to QUAD12X')), ...
    'sequencer auto without the Datapixx MEX: warned, and on');
status = PsychMetal('ProPixxStatus');
ok(~status.library && ~isempty(strfind(status.message, 'libdpx was not found')), 'ProPixxStatus without the MEX');
refused(@() PsychMetal('ProPixxWake'), 'libdpx was not found');
% Psychtoolbox's placeholder Datapixx.m (it calls AssertMex) is not VPixx's MEX.
placeholderDir = fullfile(fileparts(mfilename('fullpath')), 'fake_vpixx', 'ptb_placeholder');
addpath(placeholderDir);
status = PsychMetal('ProPixxStatus');
rmpath(placeholderDir);
clear Datapixx
ok(~status.library && ~isempty(strfind(status.message, 'not on the path')), ...
    'PTB''s placeholder Datapixx.m is not taken for the MEX, and is not run');
% A Datapixx that cannot even open counts as missing, not as present but broken.
brokenDir = fullfile(fileparts(mfilename('fullpath')), 'fake_vpixx', 'broken');
addpath(brokenDir);
status = PsychMetal('ProPixxStatus');
rmpath(brokenDir);
clear Datapixx
ok(~status.library && ~isempty(strfind(status.message, 'could not be used: Datapixx: Invalid MEX-file')), ...
    'a Datapixx MEX that cannot open counts as missing');
PsychMetal('ProPixx', w, 0);
refused(@() PsychMetal('ProPixx', w, 4, [], true), 'Datapixx');
ok(isequal(PsychMetal('Rect', w), [0 0 1920 1080]), 'a refused sequencer leaves the window whole');
PsychMetal('ProPixx', w, 4, [], false);
PsychMetal('FillRect', w, 255);
PsychMetal('Close', w);

% The projector, through a stand-in for the Datapixx MEX.
fakeDir = fullfile(fileparts(mfilename('fullpath')), 'fake_vpixx', 'matlab');
addpath(fakeDir);
Datapixx('FakeReset');
status = PsychMetal('ProPixxStatus');
ok(status.library && status.ready && status.propixx && ~status.controller && status.awake && ...
    strcmp(status.program, 'RGB') && isempty(status.message) && ~isfield(status, 'woke'), 'ProPixxStatus');
D = Datapixx('FakeState');
ok(~D.open && ~any(strcmp(D.calls, 'SetPropixxDlpSequenceProgram')) && ~any(strcmp(D.calls, 'SetPropixxAwake')), ...
    'ProPixxStatus reads, changes nothing and closes');
Datapixx('FakeReset', 'awake', false);
status = PsychMetal('ProPixxWake');
D = Datapixx('FakeState');
ok(status.awake && D.awake, 'ProPixxWake');
status = PsychMetal('ProPixxSleep');
D = Datapixx('FakeState');
ok(~status.awake && ~D.awake, 'ProPixxSleep');
Datapixx('FakeReset', 'ready', false);
refused(@() PsychMetal('ProPixxWake'), 'No VPixx device answered');
D = Datapixx('FakeState');
ok(~D.open, 'the connection is closed after a failure');
Datapixx('FakeReset', 'propixx', false, 'controller', true);
status = PsychMetal('ProPixxStatus');
ok(isempty(status.message), 'the controller alone answers for the projector');
w = opened([0 0 0], false);
Datapixx('FakeReset', 'awake', false);
said = evalc('PsychMetal(''ProPixx'', w, 12);');
D = Datapixx('FakeState');
ok(D.program == 5 && D.awake && ~D.open, 'ProPixx: woke the projector, set QUAD12X (5), closed');
ok(~isempty(strfind(said, 'was asleep; woke it')) && ~isempty(strfind(said, 'set to QUAD12X')), 'ProPixx says what it did');
evalc('PsychMetal(''ProPixx'', w, 0);');
D = Datapixx('FakeState');
ok(D.program == 0, 'off: RGB is back');
Datapixx('FakeReset', 'program', 1);
evalc('PsychMetal(''ProPixx'', w, 4);');
evalc('PsychMetal(''Close'', w);');
D = Datapixx('FakeState');
ok(D.program == 1, 'Close: the program it was in (RB3D) is back');
w = opened([0 0 0], false);
Datapixx('FakeReset', 'stubborn', true);
refused(@() PsychMetal('ProPixx', w, 12, [], true), 'reports RGB after being set to QUAD12X');
ok(isequal(PsychMetal('Rect', w), [0 0 1920 1080]), 'refused: the window is whole');
Datapixx('FakeReset', 'getter', false, 'program', 1);
evalc('PsychMetal(''ProPixx'', w, 4);');
status = PsychMetal('ProPixxStatus');
ok(isempty(status.program) && isempty(status.message), 'a MEX with no getter: program unknown, no complaint');
evalc('PsychMetal(''ProPixx'', w, 0);');
D = Datapixx('FakeState');
ok(D.program == 0, 'a MEX with no getter: RGB put back, the program before unknown');
Datapixx('FakeReset');
PsychMetal('ProPixx', w, 4, [], false);
D = Datapixx('FakeState');
ok(isempty(D.calls), 'sequencer false: the projector is not touched');
PsychMetal('Close', w);
rmpath(fakeDir);
clear Datapixx

% The projector through VPixx's libdpx, in the engine: a stand-in built from
% tests/fake_vpixx/fake_libdpx.c, loaded with dlopen as libdpx.dylib would be. It
% is preferred to the Datapixx MEX, and once loaded stays loaded.
fakeSo = getenv('PM_TEST_FAKE_LIBDPX');
scratch = tempname(); mkdir(scratch);
if isempty(fakeSo)
 fakeSo = fullfile(scratch, 'libdpx_fake.so');
 [failed, said] = system(sprintf('cc -shared -fPIC -O1 "%s" -o "%s"', ...
     fullfile(fileparts(mfilename('fullpath')), 'fake_vpixx', 'fake_libdpx.c'), fakeSo));
 if failed, error('test_propixx: could not build the fake libdpx: %s', said); end
end
callLog = fullfile(scratch, 'calls.txt');
setenv('PM_FAKE_LIBDPX_LOG', callLog);
setenv('PSYCHMETAL_LIBDPX', fakeSo);
deviceRun = 0;
device('');
status = PsychMetal('ProPixxStatus');
ok(status.library && strcmp(status.path, fakeSo) && status.ready && status.propixx && status.awake && ...
    strcmp(status.program, 'RGB') && isempty(status.message), 'ProPixxStatus through libdpx');
c = calls();
ok(strcmp(c{1}, 'DPxOpen') && strcmp(c{end}, 'DPxClose') && ~any(strcmp(c, 'DPxSetPPxDlpSeqPgrm')), ...
    'ProPixxStatus opens, reads, closes');
device('awake=0');
status = PsychMetal('ProPixxWake');
ok(status.awake, 'ProPixxWake through libdpx');
status = PsychMetal('ProPixxSleep');
ok(~status.awake, 'ProPixxSleep through libdpx');
device('program=0x90');
status = PsychMetal('ProPixxStatus');
ok(strcmp(status.program, 'GREY3X'), 'program names from register values');
w = opened([0 0 0], false);
device('awake=0,program=0x10');
said = evalc('PsychMetal(''ProPixx'', w, 12);');
status = PsychMetal('ProPixxStatus');
ok(strcmp(status.program, 'QUAD12X') && status.awake && ~isempty(strfind(said, 'woke it')), ...
    'ProPixx through libdpx: woken, QUAD12X');
evalc('PsychMetal(''ProPixx'', w, 0);');
status = PsychMetal('ProPixxStatus');
ok(strcmp(status.program, 'RB3D'), 'off: the program it was in is back');
device('stubborn=1');
refused(@() PsychMetal('ProPixx', w, 12, [], true), 'reports RGB after being set to QUAD12X');
PsychMetal('Close', w);
setenv('PSYCHMETAL_LIBDPX', ''); setenv('PM_FAKE_LIBDPX', ''); setenv('PM_FAKE_LIBDPX_LOG', '');

setenv('PM_MOCK_MOUSE', '-1,0,0');
r = evalcReport(@() PsychMetalPropellerDemo(0.15, struct('sequencer', false)));
ok(isequal(r.rates, [1440 720 480 240 120 60]) && r.frames >= 1 && r.subFrames == 12 * r.frames && r.dropped == 0, 'demo 12x');
r = evalcReport(@() PsychMetalPropellerDemo(0.15, struct('mode', 4, 'speed', -2, 'blades', 3, 'sequencer', false)));
ok(isequal(r.rates, [480 240 120 60]) && r.frames >= 3 && r.subFrames == 4 * r.frames, 'demo 4x');
fprintf('PASS: ProPixx fast modes in Octave/MATLAB (%d checks).\n', checks);

 function device(fields)
  % A fresh fake device, and an empty call log.
  deviceRun = deviceRun + 1;
  setenv('PM_FAKE_LIBDPX', sprintf('%s,run=%d', fields, deviceRun));
  fclose(fopen(callLog, 'w'));
 end
 function c = calls()
  c = strsplit(strtrim(fileread(callLog)), sprintf('\n'));
 end
 function ok(cond, what)
  if ~cond, error('test_propixx: %s', what); end
  checks = checks + 1;
 end
 function refused(fn, text)
  try
   fn();
  catch e
   ok(~isempty(strfind(e.message, text)), sprintf('refused for the wrong reason: %s', e.message));
   return;
  end
  error('test_propixx: accepted, expected "%s"', text);
 end
end

function w = opened(colour, readback)
setenv('PM_MOCK_DISPLAY', '1920x1080@120');
evalc('w = PsychMetal(''OpenWindow'', struct(''screen'', 0, ''backgroundColor'', colour, ''readback'', readback));');
end

function r = evalcReport(fn)
evalc('r = fn();');
end
