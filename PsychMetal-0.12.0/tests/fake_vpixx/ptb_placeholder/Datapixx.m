function varargout = Datapixx(varargin)
% A stand-in for Psychtoolbox's Datapixx.m, for PsychMetal's tests only: PTB ships
% its Datapixx help text as Datapixx.m, which calls AssertMex and fails where PTB has
% no Datapixx MEX for the host (Octave on macOS). PsychMetal must not take it for
% VPixx's MEX. Not PTB's code.
AssertMex('Datapixx.m');
error('Datapixx: this placeholder was executed; PsychMetal should not have called it.');
end
