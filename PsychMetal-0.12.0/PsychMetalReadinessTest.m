function report=PsychMetalReadinessTest(seconds,profile)
% Explicit blank-frame cadence check; no measurement of emitted light/sound.
if nargin<1,seconds=5;end
if nargin<2,profile=[];end
assert(isnumeric(seconds)&&isreal(seconds)&&isscalar(seconds)&&isfinite(seconds)&&seconds>=2&&seconds<=120,'seconds must be 2..120.');
[w,~,ifi]=PsychMetal('OpenWindow');guard=onCleanup(@() PsychMetal('Close',w));
if ~isempty(profile),PsychMetalCalibration('Apply',w,profile);end
warmup=max(60,round(1/ifi));measured=max(60,round(seconds/ifi));escape=PsychMetal('KbName','ESCAPE');
for frame=1:warmup+measured
 [~,~,keys]=PsychMetal('KbCheck');if keys(escape),break;end
 PsychMetal('FillRect',w,0);PsychMetal('Flip',w);
end
report=PsychMetalPreflight(w,profile,struct('discard',warmup));
for k=1:numel(report.checks),c=report.checks(k);fprintf('%7s  %s: %s\n',c.status,c.name,c.detail);end
fprintf('Software readiness: %s. Physical onset/photometry are not certified.\n',report.softwareReadiness);
end
