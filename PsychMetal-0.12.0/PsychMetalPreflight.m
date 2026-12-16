function report=PsychMetalPreflight(w,profile,options)
% Explicit readiness report; submits no frames and changes no device settings.
% report=PsychMetalPreflight(w,profile,struct('minSamples',60,'discard',0,'strict',false))
% [] for w collects environment only; [] for profile omits calibration checks.
% Run outside timed trials: Diagnostic may wait for outstanding work.
if nargin<1,w=[];end
if nargin<2,profile=[];end
if nargin<3,options=struct();end
o=struct('minSamples',60,'discard',0,'strict',false);
assert(isstruct(options)&&isscalar(options),'Options must be a scalar struct.');
names=fieldnames(options);
for k=1:numel(names),assert(isfield(o,names{k}),'Unknown preflight option.');o.(names{k})=options.(names{k});end
assert(isnumeric(o.minSamples)&&isreal(o.minSamples)&&isscalar(o.minSamples)&&isfinite(o.minSamples)&&o.minSamples>=2&&o.minSamples==fix(o.minSamples),'minSamples must be an integer >=2.');
assert(isnumeric(o.discard)&&isreal(o.discard)&&isscalar(o.discard)&&isfinite(o.discard)&&o.discard>=0&&o.discard==fix(o.discard),'discard must be a nonnegative integer.');
assert(islogical(o.strict)&&isscalar(o.strict),'strict must be logical.');
e=PsychMetal('Environment');d=struct();s=struct();ifi=[];
if ~isempty(w),d=PsychMetal('Diagnostic',w);s=d.summary;ifi=PsychMetal('GetFlipInterval',w);end
checks=struct('name',{},'status',{},'detail',{});
if isfield(e,'gpuAvailable'),status='fail';if e.gpuAvailable,status='pass';end;else,status='unknown';end
checks=add(checks,'metalDevice',status,'Engine-reported Metal device availability.');
status='unknown';if isfield(e,'debuggerAttached'),status='pass';if e.debuggerAttached,status='warn';end;end
checks=add(checks,'debugger',status,'Debugger instrumentation can disturb timing.');
status='unknown';
if isfield(d,'startup')&&~isempty(d.startup.status)
 status='fail';a=d.startup.status;if numel(a)>=2&&all(a(end-1:end)==0),status='pass';end
end
checks=add(checks,'startup',status,'Requires two consecutive confirmed background presentations.');
dimensions=isfield(s,'renderWidth')&&isfield(s,'renderHeight');
if dimensions
 dims=[s.renderWidth s.renderHeight];
 dimensions=isnumeric(s.renderWidth)&&isnumeric(s.renderHeight)&&isscalar(s.renderWidth)&&isscalar(s.renderHeight)&& ...
     isreal(dims)&&all(isfinite(dims))&&all(dims>0)&&all(dims==fix(dims));
end
status='unknown';if dimensions,status='pass';end
checks=add(checks,'renderSurface',status,'Render dimensions do not measure physical screen size.');
status='unknown';if isfield(s,'readbackEnabled'),status='pass';if s.readbackEnabled,status='warn';end;end
checks=add(checks,'readback',status,'Readback copies perturb timing.');
t=[];a=[];
if isfield(d,'actualTimestamp'),t=double(d.actualTimestamp(:));a=double(d.actualStatus(:));end
assert(numel(t)==numel(a),'Timestamp/status lengths differ.');
start=min(o.discard,numel(t))+1;t=t(start:end);a=a(start:end);
good=a==0&isfinite(t)&t>0;intervals=diff(t);intervals=intervals(good(1:end-1)&good(2:end));
long=NaN;short=NaN;
if ~isempty(ifi),long=sum(intervals>1.5*ifi);short=sum(intervals<.5*ifi);end
errors=sum(ismember(a,[1 3 4]));status='unknown';
if errors>0||long>0||short>0,status='fail';
elseif ~isempty(ifi)&&sum(good)>=o.minSamples&&numel(intervals)>=o.minSamples-1&&all(good),status='pass';end
checks=add(checks,'cadence',status,'Only adjacent confirmed frames count; this is the recorded workload, not a guarantee for future trials.');
if ~isempty(profile)
 profile=PsychMetalCalibration('Validate',profile);status='unknown';
 if dimensions,status='fail';if isequal(profile.pixelSize,[s.renderWidth s.renderHeight]),status='pass';end;end
 checks=add(checks,'profileDimensions',status,'Profile must match actual render pixels.');
 spec=profile.gamma;if isempty(spec),spec=profile.lut;end
 status='unknown';
 if ~isempty(w)&&~isempty(spec)
  active=PsychMetal('Linearize',w);status='fail';if isequal(double(active(:)),double(spec(:)))&&(~isfield(s,'bitDepth')||s.bitDepth~=16),status='pass';end
 end
 checks=add(checks,'profileTransfer',status,'Measurements are supplied by the user and are not physically verified.');
else
 checks=add(checks,'calibrationProfile','unknown','No measured geometry/SDR profile supplied.');
end
keyboard=PsychMetal('KbQueueStatus');status='unknown';
if keyboard.created&&keyboard.running
 status='warn';if keyboard.eventTimestamps,status='pass';end
 if keyboard.dropped>0,status='fail';end
end
checks=add(checks,'keyboardTimestamps',status,'Queue reports event timestamps or polling, including lost events.');
audio=PsychMetal('AudioStatus');
if audio.open
 status='warn';if audio.info.timed,status='pass';end
 if audio.lostEvents>0||audio.clippedSamples>0,status='fail';end
 checks=add(checks,'audioTimingModel',status,'Device-reported latency/route model; not measured speaker or audiovisual onset.');
end
result='pass';statuses={checks.status};
if any(ismember(statuses,{'warn','unknown'})),result='needs-review';end
if any(strcmp(statuses,'fail')),result='fail';end
hz=NaN;if ~isempty(intervals)&&mean(intervals)>0,hz=1/mean(intervals);end
if isempty(ifi),ifi=NaN;end
timing=struct('expectedIFI',ifi,'frames',numel(t),'confirmed',sum(good),'unconfirmed',sum(~good),...
 'errorStatuses',errors,'longIntervals',long,'shortIntervals',short,'adjacentIntervals',numel(intervals),'measuredHz',hz);
report=struct('schemaVersion',1,'softwareReadiness',result,'checks',checks,'environment',e,'window',s,...
 'keyboard',keyboard,'audio',audio,'profile',profile,'timing',timing,'physicalTimingVerified',false,'physicalCalibrationVerified',false);
if o.strict&&~strcmp(result,'pass'),error('PsychMetal:Preflight','Preflight needs review; inspect checks before running.');end
end
function c=add(c,name,status,detail)
c(end+1)=struct('name',name,'status',status,'detail',detail);
end
