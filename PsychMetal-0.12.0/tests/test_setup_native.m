function test_setup_native()
% Called against the scripted MEX by test_frontends.py, never a physical display.
setenv('PM_MOCK_DISPLAY','640x400@60');setenv('PM_MOCK_MOUSE','-1,0,0');
[w,r]=PsychMetal('OpenWindow');guard=onCleanup(@() PsychMetal('Close',w));
p=PsychMetalCalibration('Create',r(3:4),[400 250],600,struct('gamma',2.2));
a=PsychMetalCalibration('Apply',w,p);assert(a.transferApplied);
for k=1:80,PsychMetal('FillRect',w,0);PsychMetal('Flip',w);end
report=PsychMetalPreflight(w,p);
checks=report.checks;names={checks.name};
assert(strcmp(checks(strcmp(names,'profileDimensions')).status,'pass'));
assert(strcmp(checks(strcmp(names,'profileTransfer')).status,'pass'));
assert(strcmp(checks(strcmp(names,'cadence')).status,'pass'));
assert(~report.physicalTimingVerified&&~report.physicalCalibrationVerified);
bad=p;bad.pixelSize(1)=bad.pixelSize(1)+1;
before=PsychMetal('Linearize',w);failed=false;
try,PsychMetalCalibration('Apply',w,bad);catch,failed=true;end
assert(failed&&isequal(before,PsychMetal('Linearize',w)));
disp('PASS: setup helpers through actual MATLAB/Octave wrapper and scripted MEX.');
end
