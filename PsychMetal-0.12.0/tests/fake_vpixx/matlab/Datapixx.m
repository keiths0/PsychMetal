function varargout = Datapixx(command, varargin)
% A stand-in for VPixx's Datapixx MEX, for PsychMetal's tests only: the few
% subcommands PsychMetal calls, on a PROPixx held in memory. Not VPixx's code.
% Datapixx('FakeReset', field, value, ...) sets the device; Datapixx('FakeState')
% returns it, with calls, every subcommand in order. getter false makes
% GetPropixxDlpSequenceProgram fail, as it may in a MEX without it.
persistent D
if isempty(D) || strcmp(command, 'FakeReset')
 D = struct('ready', true, 'propixx', true, 'controller', false, 'awake', true, 'program', 0, ...
     'stubborn', false, 'getter', true, 'open', false, 'calls', {{}}, 'pending', struct());
 if strcmp(command, 'FakeReset')
  for k = 1:2:numel(varargin), D.(varargin{k}) = varargin{k + 1}; end
  return;
 end
end
if strcmp(command, 'FakeState'), varargout = {D}; return; end
D.calls{end + 1} = command;
if ~strcmp(command, 'Open') && ~D.open, error('Datapixx: Open was not called.'); end
switch command
 case 'Open', D.open = true; varargout = {double(D.ready)};
 case 'Close', D.open = false;
 case 'IsReady', varargout = {double(D.ready)};
 case 'IsPropixx', varargout = {double(D.ready && D.propixx)};
 case 'IsPropixxCtrl', varargout = {double(D.ready && D.controller)};
 case 'IsPropixxAwake', varargout = {double(D.awake)};
 case 'SetPropixxAwake', D.pending.awake = true;
 case 'SetPropixxSleep', D.pending.awake = false;
 case 'SetPropixxDlpSequenceProgram', D.pending.program = varargin{1};
 case 'GetPropixxDlpSequenceProgram'
  if ~D.getter, error('Datapixx: unknown subcommand GetPropixxDlpSequenceProgram.'); end
  varargout = {D.program};
 case 'RegWrRd'
  p = D.pending;
  if D.stubborn && isfield(p, 'program'), p = rmfield(p, 'program'); end
  for f = fieldnames(p)', D.(f{1}) = p.(f{1}); end
  D.pending = struct();
 otherwise, error('Datapixx: the fake has no %s.', command);
end
end
