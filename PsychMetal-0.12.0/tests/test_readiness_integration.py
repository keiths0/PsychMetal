"""Setup helpers through real Python bindings against the scripted native engine."""
import os,tempfile
from pathlib import Path
import numpy as np
import psychmetal as pm
import readiness_demo
os.environ['PM_MOCK_DISPLAY']='640x400@60';os.environ['PM_MOCK_MOUSE']='-1,0,0'
p=pm.calibration.make_profile([640,400],[400,250],600,gamma=2.2)
with pm.open_window() as (w,rect,ifi):
 applied=pm.calibration.apply(w,p);assert applied['transferApplied']
 for _ in range(80):pm.fill_rect(w,0);pm.flip(w)
 report=pm.readiness.collect(w,profile=p)
 statuses={c['name']:c['status'] for c in report['checks']}
 assert statuses['cadence']=='pass' and statuses['profileTransfer']=='pass' and statuses['profileDimensions']=='pass'
 assert statuses['keyboardTimestamps']=='unknown' and report['softwareReadiness']=='needs-review'
 bad=pm.calibration.make_profile([641,400],[400,250],600,gamma=2.4)
 before=pm.linearize(w).copy()
 try:pm.calibration.apply(w,bad)
 except ValueError:pass
 else:raise AssertionError('Mismatched profile accepted')
 assert np.array_equal(pm.linearize(w),before),'Rejected profile mutated the window'
 with tempfile.TemporaryDirectory() as t:
  path=Path(t)/'preflight.json';pm.readiness.save(report,path);assert 'NaN' not in path.read_text()
  try:pm.readiness.save(report,path)
  except FileExistsError:pass
  else:raise AssertionError('Report overwrote prior evidence')
 html=pm.readiness.to_html(report);assert '<table>' in html
 report['checks'][0]['detail']='<script>unsafe</script>'
 assert '<script>' not in pm.readiness.to_html(report)
r=pm.run(readiness_demo.readiness_demo,2)
assert r['timing']['confirmed']>=60 and 'report_html' in r and pm._S is None
print('PASS: actual binding profile application, mismatch rollback, cadence, strict JSON/no-replace reports and readiness example.')
