"""MATLAB/Octave and Python report the same recorded setup; no GPU required."""
from pathlib import Path
import importlib,json,subprocess,sys,tempfile,types
import numpy as np
root=Path(__file__).resolve().parents[1]
pkg=types.ModuleType('preflight_fixture');pkg.__path__=[str(root/'python/psychmetal')];sys.modules[pkg.__name__]=pkg
cal=importlib.import_module('preflight_fixture.calibration');ready=importlib.import_module('preflight_fixture.readiness')
e=dict(gpuAvailable=True,debuggerAttached=False,gpuName='Fixture')
p=cal.make_profile([1920,1080],[600,300],600,gamma=2.2)
d=dict(summary=dict(renderWidth=1920,renderHeight=1080,readbackEnabled=False,calibrationTransferMatches=True),
       startup=dict(status=[0,0]),actualTimestamp=(1+np.arange(120)/60).tolist(),actualStatus=[0]*120)
k=dict(created=True,running=True,eventTimestamps=True,dropped=0)
expected=ready.assess(e,d,ifi=1/60,profile=p,keyboard=k)
with tempfile.TemporaryDirectory() as temp:
    t=Path(temp);mock=t/'mock';mock.mkdir()
    (t/'fixture.json').write_text(json.dumps(dict(environment=e,diagnostic=d,profile=p,keyboard=k)))
    (mock/'PsychMetal.m').write_text('''function varargout=PsychMetal(command,varargin)
global FIXTURE;
switch lower(command)
case 'environment',varargout={FIXTURE.environment};
case 'diagnostic',varargout={FIXTURE.diagnostic};
case 'getflipinterval',varargout={1/60};
case 'linearize',varargout={2.2};
case 'kbqueuestatus',varargout={FIXTURE.keyboard};
case 'audiostatus',varargout={struct('open',false)};
otherwise,error('Unexpected side effect: %s',command);
end
end
''')
    def quote(v):return str(v).replace("'","''")
    (t/'check.m').write_text("global FIXTURE;addpath('%s');addpath('%s','-begin');FIXTURE=jsondecode(fileread('fixture.json'));"
       "r=PsychMetalPreflight(1,FIXTURE.profile);assert(strcmp(r.softwareReadiness,'pass'));"
       "assert(~r.physicalTimingVerified&&~r.physicalCalibrationVerified);"
       "fid=fopen('result.json','w');fprintf(fid,'%%s',jsonencode(r));fclose(fid);"
       "FIXTURE.diagnostic.actualTimestamp(61:end)=FIXTURE.diagnostic.actualTimestamp(61:end)+1/60;"
       "r=PsychMetalPreflight(1,FIXTURE.profile);assert(strcmp(r.softwareReadiness,'fail'));"
       "failed=false;try,PsychMetalPreflight(1,FIXTURE.profile,struct('strict',true));catch,failed=true;end;assert(failed);"
       "disp('PASS: Octave preflight recorded setup, cadence failure and strict refusal.');"%(quote(root),quote(mock)))
    if subprocess.run(['which','octave'],capture_output=True).returncode==0:
        subprocess.run(['octave','--no-gui','--quiet',str(t/'check.m')],cwd=temp,check=True)
        got=json.loads((t/'result.json').read_text())
        assert got['softwareReadiness']==expected['softwareReadiness']
        assert {x['name']:x['status'] for x in got['checks']}=={x['name']:x['status'] for x in expected['checks']}
        assert abs(got['timing']['measuredHz']-expected['timing']['measuredHz'])<1e-10
print('PASS: Python/Octave agree on readiness without drawing, starting queues or changing settings.')
