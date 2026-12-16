"""Public statistics and setup boundary regressions; no native binary required."""
import ast
import importlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import numpy as np
root = Path(__file__).resolve().parents[1]
# Execute the actual Python statistics/validator bodies without engine setup.
tree = ast.parse((root/'python/psychmetal/__init__.py').read_text())
functions = {'_fail', '_check', '_real', '_number', 'frame_stats'}
unit = ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in functions], type_ignores=[])
ns = dict(_np=np, _math=math, PsychMetalError=ValueError,
          _SCALAR_TYPES=(bool,int,float,np.bool_,np.integer,np.floating), _NONE=np.empty(0))
exec(compile(unit, 'public-statistics', 'exec'), ns)
stats = ns['frame_stats']
def reject(fn, *a, **k):
    try: fn(*a, **k)
    except (ValueError, TypeError): return
    raise AssertionError('Invalid argument was accepted')
d = dict(actualStatus=[0,0,0,0], actualTimestamp=[0,1,1+1/60,1+2/60])
s = stats(dict(d,actualStatus=np.zeros((4,1))),1/60)
assert s['confirmed']==3 and s['unconfirmed']==1 and abs(s['achievedHz']-60)<1e-10
for bad in (-1, .5, float('nan'), float('inf'), True): reject(stats,d,1/60,bad)
reject(stats,d,True)
reject(stats,dict(d,actualTimestamp=[1]),1/60)
reject(stats,dict(d,measuredLeadMs=[1]),1/60)
assert math.isnan(stats(dict(actualStatus=[0,0],actualTimestamp=[1,1]),1/60)['achievedHz'])
assert stats(d,1/60,999)['frames']==0
assert stats(d,1/60,None)['frames']==4
assert list(stats(dict(actualStatus=[0,0,0],actualTimestamp=[1,2,7]),2)['gaps'])==[1,3]
pkg=types.ModuleType('api_setup');pkg.__path__=[str(root/'python/psychmetal')];sys.modules[pkg.__name__]=pkg
cal=importlib.import_module('api_setup.calibration');ready=importlib.import_module('api_setup.readiness')
p=cal.make_profile([1920,1080],[600,300],600)
for schema in ([1],np.array([1]),True,'1',{},None): reject(cal.validate,dict(p,schemaVersion=schema))
assert cal.validate(dict(p,schemaVersion=np.int64(1)))['schemaVersion']==1
json.dumps(cal.validate(dict(p,schemaVersion=np.int64(1))),allow_nan=False)
e=dict(gpuAvailable=True,debuggerAttached=False)
for k in ([],False,42): reject(ready.assess,e,keyboard=k)
reject(ready.assess,e,audio=dict(info=[]))
reject(ready.assess,e,audio=dict(open=True,info=None))
assert ready.assess(e,audio=dict(open=False,info=None))['audio']['info'] is None
reject(ready.assess,e,dict(startup=[]))
a=ready.assess(e,dict(summary=dict(renderWidth=True,renderHeight=1080)))
assert next(c['status'] for c in a['checks'] if c['name']=='renderSurface')=='unknown'
a=ready.assess(e)
schemas=json.loads((root/'API-CONTRACT.json').read_text())['schemas']
assert sorted(p)==schemas['calibration']
assert sorted(a)==schemas['readiness']
assert sorted(a['timing'])==schemas['readinessTiming']
e['gpuAvailable']=False
assert a['environment']['gpuAvailable'] is True  # immutable historical snapshot
if shutil.which('octave'):
    with tempfile.TemporaryDirectory() as tmp:
        q=str(root).replace("'","''")
        script=Path(tmp)/'check.m'
        script.write_text("addpath('%s');d=struct('actualStatus',[0 0 0 0],'actualTimestamp',[0 1 1+1/60 1+2/60]);"
          "d.actualStatus=d.actualStatus(:);s=PsychMetalFrameStats(d,1/60);assert(s.confirmed==3&&s.unconfirmed==1&&abs(s.achievedHz-60)<1e-10);"
          "for bad={-1,.5,NaN,Inf,true},failed=false;try,PsychMetalFrameStats(d,1/60,bad{1});catch,failed=true;end;assert(failed);end;"
          "ties=struct('actualStatus',[0 0 0],'actualTimestamp',[1 2 7]);ties=PsychMetalFrameStats(ties,2);assert(isequal(ties.gaps,[1 3]));"
          "d.actualTimestamp=1;failed=false;try,PsychMetalFrameStats(d,1/60);catch,failed=true;end;assert(failed);"
          "disp('PASS: Octave statistics boundary contract.');"%q)
        subprocess.run(['octave','--no-gui','--quiet',str(script)],cwd=tmp,check=True)
print('PASS: discard/IFI validation, history shape, positive confirmation times, stable profile schema and independent readiness snapshots.')
