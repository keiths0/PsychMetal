"""Geometry/profile integrity and truthful readiness decisions, without hardware."""
from pathlib import Path
import importlib
import json
import os
import subprocess
import sys
import tempfile
import types
import numpy as np
root=Path(__file__).resolve().parents[1]
package=types.ModuleType('setup_fixture');package.__path__=[str(root/'python/psychmetal')]
sys.modules[package.__name__]=package
cal=importlib.import_module('setup_fixture.calibration')
ready=importlib.import_module('setup_fixture.readiness')


def reject(fn,*args,**kwargs):
    try:fn(*args,**kwargs)
    except (ValueError,FileExistsError,RuntimeError):return
    raise AssertionError('Expected refusal')


p=cal.make_profile([1920,1080],[600,300],600,gamma=2.2,name='Measured setup')
for axis in ('x','y'):
    a=np.array([-50.,-2.,0.,2.,50.]);px=cal.deg_to_px(p,a,axis)
    assert np.allclose(cal.px_to_deg(p,px,axis),a,atol=1e-12)
    a=np.array([0.,2.,50.,150.]);px=cal.deg_to_px(p,a,axis,extent=True)
    assert np.allclose(cal.px_to_deg(p,px,axis,extent=True),a,atol=1e-12)
assert np.isclose(cal.deg_to_px(p,1,'x'),600*np.tan(np.pi/180)*3.2)
assert cal.deg_to_px(p,1,'y')>cal.deg_to_px(p,1,'x')
reject(cal.deg_to_px,p,90);reject(cal.deg_to_px,p,-1,extent=True)
reject(cal.make_profile,[1920,1080],[600,300],0)
reject(cal.make_profile,[1920.5,1080],[600,300],600)
reject(cal.make_profile,[1920,1080],[600,300],True)
reject(cal.make_profile,[1920,1080],[600,300],600,gamma=2.2,lut=[[0,0,0],[1,1,1]])
reject(cal.make_profile,[1920,1080],[600,300],600,lut=[[1,0,0],[0,1,1]])
bad=dict(p);bad['distanceMM']=600;reject(cal.validate,bad)
# Normalization is independent of mutable input arrays.
source=np.array([1920,1080]);q=cal.make_profile(source,[600,300],600);source[0]=1;assert q['pixelSize'][0]==1920
with tempfile.TemporaryDirectory(prefix='pm-setup-') as temp:
    path=Path(temp)/"profile 'quoted'.json"
    cal.save(p,path);assert cal.load(path)==p;reject(cal.save,p,path)
    # Cross-language reading, conversions, saving and no-replace behavior.
    script=Path(temp)/'check.m'
    def mquote(s):return str(s).replace("'","''")
    script.write_text("addpath('%s');p=PsychMetalCalibration('Load','%s');"
      "assert(isequal(p.pixelSize,[1920 1080]));"
      "x=PsychMetalCalibration('DegToPx',p,[-50 0 50],'x',false);"
      "a=PsychMetalCalibration('PxToDeg',p,x,'x',false);assert(max(abs(a-[-50 0 50]))<1e-10);"
      "PsychMetalCalibration('Save',p,'%s');failed=false;"
      "try,PsychMetalCalibration('Save',p,'%s');catch,failed=true;end;assert(failed);"
      "failed=false;try,PsychMetalCalibration('Save',p,'.');catch,failed=true;end;assert(failed);disp('PASS: Octave profile interoperability and no-replace save.');"
      %(mquote(root),mquote(path),mquote(Path(temp)/"octave 'result'.json"),mquote(Path(temp)/"octave 'result'.json")))
    if subprocess.run(['which','octave'],capture_output=True).returncode==0:
        subprocess.run(['octave','--no-gui','--quiet',str(script)],check=True)
        assert cal.load(Path(temp)/"octave 'result'.json")==p
# Cadence uses adjacent confirmations: gaps and pending frames cannot count as passes.
e=dict(gpuAvailable=True,gpuName='Fixture',debuggerAttached=False)
s=dict(renderWidth=1920,renderHeight=1080,readbackEnabled=False,calibrationTransferMatches=True)
d=dict(summary=s,startup=dict(status=[0,0]),actualStatus=np.zeros(120),actualTimestamp=1+np.arange(120)/60)
k=dict(created=True,running=True,eventTimestamps=True,dropped=0)
a=ready.assess(e,d,ifi=1/60,profile=p,keyboard=k)
assert a['softwareReadiness']=='pass' and not a['physicalTimingVerified'] and not a['physicalCalibrationVerified']
assert a['timing']['confirmed']==120
shift=dict(d);t=d['actualTimestamp'].copy();t[60:]+=1/60;shift['actualTimestamp']=t
assert ready.assess(e,shift,ifi=1/60,profile=p,keyboard=k)['softwareReadiness']=='fail'
short=dict(d);short['actualStatus']=np.zeros(4);short['actualTimestamp']=1+np.arange(4)/60
assert ready.assess(e,short,ifi=1/60)['softwareReadiness']=='needs-review'
assert ready.assess(e)['softwareReadiness']=='needs-review'
readback=dict(d,summary=dict(s,readbackEnabled=True));assert ready.assess(e,readback,ifi=1/60,profile=p,keyboard=k)['softwareReadiness']=='needs-review'
profile=cal.make_profile([2560,1440],[600,300],600)
assert ready.assess(e,d,ifi=1/60,profile=profile,keyboard=k)['softwareReadiness']=='fail'
assert ready.assess(e,d,ifi=1/60,profile=p,keyboard=dict(k,dropped=1))['softwareReadiness']=='fail'
assert ready.assess(e,d,ifi=1/60,profile=p,keyboard=dict(k,eventTimestamps=False))['softwareReadiness']=='needs-review'
assert ready.assess(e,d,profile=p,keyboard=k)['softwareReadiness']=='needs-review'
reject(ready.assess,e,dict(d,actualTimestamp=[1]),ifi=1/60)
reject(ready.assess,e,min_samples=1);reject(ready.assess,e,discard=-1)
print('PASS: exact geometry, axis conventions, profile/schema integrity, cross-language files, and bounded truthful readiness decisions.')

audio=dict(open=True,info=dict(timed=True,outputLatency=.01),lostEvents=0,clippedSamples=0)
assert ready.assess(e,d,ifi=1/60,profile=p,keyboard=k,audio=audio)['softwareReadiness']=='pass'
assert ready.assess(e,d,ifi=1/60,profile=p,keyboard=k,audio=dict(audio,lostEvents=1))['softwareReadiness']=='fail'
assert ready.assess(e,d,ifi=1/60,profile=p,keyboard=k,audio=dict(audio,info=dict(timed=False)))['softwareReadiness']=='needs-review'
assert ready.assess(e,dict(d,summary=dict(s,bitDepth=16)),ifi=1/60,profile=p,keyboard=k)['softwareReadiness']=='fail'
print('PASS: reported audio model, lost events, route uncertainty and SDR/HDR profile separation.')
