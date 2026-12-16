"""Fail on unreviewed public signatures/defaults/exports/help/recipe changes."""
import copy
import json
from pathlib import Path
from api_contract import collect, python_surface

root = Path(__file__).resolve().parents[1]
expected = json.loads((root / 'API-CONTRACT.json').read_text())
actual = collect(root)
if actual != expected:
    differences = [name for name in sorted(set(actual) | set(expected))
                   if actual.get(name) != expected.get(name)]
    raise AssertionError('API freeze changed: ' + ', '.join(differences) +
                         '. Review compatibility and API-FREEZE.md; do not silently regenerate the baseline.')
# Prove the reader detects defaults, keyword-only/positional changes, removal and addition.
source = "__all__=['draw']\ndef draw(w, size=1, *, visible=True):\n    '''Draw one item.'''\n    pass\n"
base = python_surface(source)
for changed in (source.replace('size=1','size=2'), source.replace('*, visible','visible'),
                source.replace("['draw']", '[]'), source + "\n__all__=['draw','new']\ndef new(): pass\n"):
    assert python_surface(changed) != base
assert len(actual['matlabCommands']) == len(set(actual['matlabCommands']))
print(f"PASS: API freeze: {len(actual['python'])} Python exports, "
      f"{len(actual['matlabCommands'])} MATLAB commands, "
      f"{sum(map(len, actual['namespaces'].values()))} setup functions; complete counterpart mapping.")
