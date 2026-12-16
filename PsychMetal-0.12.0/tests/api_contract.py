"""Read public declarations without importing native code or opening a display.

This is an audit aid, not a substitute for behavioral/parity tests. The baseline
is reviewed data; the regression test deliberately has no --update mode.
"""
import ast
import re
from pathlib import Path


def python_surface(source):
    tree = ast.parse(source)
    exports = []
    functions = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == '__all__':
                    exports = ast.literal_eval(node.value)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions[node.name] = dict(arguments=ast.unparse(node.args),
                                        documentation=ast.get_docstring(node) or '')
    assert len(exports) == len(set(exports)), 'Duplicate Python exports'
    for name in exports:
        assert name in functions or name == 'PsychMetalError', 'Unresolved export: ' + name
    return {name: functions.get(name, {'kind': 'exception'}) for name in sorted(exports)}


def collect(root):
    root = Path(root)
    public = {}
    for module in ('__init__', 'audio', 'imaging'):
        entries = python_surface((root / f'python/psychmetal/{module}.py').read_text())
        assert not public.keys() & entries.keys(), 'Duplicate re-export'
        public.update(entries)
    namespaces = {name: python_surface((root / f'python/psychmetal/{name}.py').read_text())
                  for name in ('calibration', 'readiness')}
    m = (root / 'PsychMetal.m').read_text()
    commands = re.findall(r"'([A-Za-z]+)'", m.split('function names=commandNames()\n', 1)[1].split('\nend', 1)[0])
    assert len(commands) == len(set(commands)), 'Duplicate MATLAB command'
    # MATLAB variable arity is described in Command? help, not its function signature.
    help_text = m.split('function printCommandHelp(name)\n', 1)[1].split('\nfunction names=commandNames()', 1)[0].strip()
    options = re.search(r"options=varargin\{1\}; allowed=\{([^}]+)\}", m).group(1)
    exceptions = {
        'environment_report': 'Environment', 'export_environment_report': 'ExportEnvironment',
        'open_export': 'OpenWindow: exportSize options',
        'frame_stats': 'PsychMetalFrameStats',
        'run': 'Python host event-loop helper', 'start': 'Python app worker helper',
        'stop': 'Python app worker helper', 'update_timeline': 'Python concurrent timeline helper',
        'read_wav': 'Python WAV convenience reader',
        'PsychMetalError': 'Python exception type',
    }
    normalized = {c.lower(): c for c in commands}
    mapping = {}
    for name in public:
        key = name.replace('_', '').lower()
        mapping[name] = exceptions.get(name, normalized.get(key))
        assert mapping[name] is not None, 'Unreviewed Python API: ' + name
    assert set(commands) <= set(mapping.values()), 'Unmapped MATLAB command'
    shared = (root / 'PsychMetalShared.cpp').read_text()
    recipes = shared.split('// ---- recipes from named options', 1)[1].split('// ---- text layout', 1)[0]
    # Includes recipe option names, defaults, numeric packing and shared validation
    # entry points. Whitespace is ignored; a semantic edit requires review.
    recipes = re.sub(r'//[^\n]*', '', recipes)
    recipes = re.sub(r'\s+', ' ', recipes).strip()
    helpers = {}
    for filename in ('PsychMetalCalibration.m', 'PsychMetalPreflight.m', 'PsychMetalFrameStats.m'):
        lines = (root / filename).read_text().splitlines()
        header = [lines[0]]
        for line in lines[1:]:
            if not line.startswith('%'): break
            header.append(line)
        helpers[filename] = '\n'.join(header)
    calibration_tree = ast.parse((root / 'python/psychmetal/calibration.py').read_text())
    profile_fields = next(sorted(ast.literal_eval(n.value)) for n in calibration_tree.body
                          if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_FIELDS' for t in n.targets))
    readiness_tree = ast.parse((root / 'python/psychmetal/readiness.py').read_text())
    assess = next(n for n in readiness_tree.body if isinstance(n, ast.FunctionDef) and n.name == 'assess')
    result = next(n.value for n in assess.body if isinstance(n, ast.Return))
    report_fields = sorted(k.arg for k in result.keywords)
    timing = next(k.value for k in result.keywords if k.arg == 'timing')
    timing_fields = sorted(k.arg for k in timing.keywords)
    preflight = (root / 'PsychMetalPreflight.m').read_text()
    def struct_fields(variable):
        body = preflight.split(variable + '=struct(', 1)[1].split(');', 1)[0]
        return sorted(re.findall(r"'([A-Za-z]+)'\s*,", body))
    assert struct_fields('report') == report_fields, 'Readiness report field parity'
    assert struct_fields('timing') == timing_fields, 'Readiness timing field parity'
    schemas = dict(calibration=profile_fields, readiness=report_fields, readinessTiming=timing_fields)
    setup_defaults = dict(preflight=re.search(r"o=struct\([^;]+;", preflight).group(0))
    header = (root / 'PsychMetalEngine.h').read_text()
    # Conservative guards for the native records backing public reports; not a
    # promise of a C++ ABI. Binding parity is checked by test_engine_header.py.
    report_records = {}
    for name in ('HDRInfo', 'EnvironmentInfo', 'TimelineResult', 'StartupRecord',
                 'FlipResult', 'FlipStatus', 'QueueResult', 'QueuedFrame', 'GridAnchor',
                 'WaitToDrawResult', 'DisplayMode', 'ScreenInfo', 'LinkInfo',
                 'MouseState', 'MouseEvent', 'TouchEvent', 'KeyState', 'KbQueueStatus',
                 'KeyEvent', 'KbCheck', 'AudioInfo', 'AudioDevice', 'AudioStatus',
                 'AudioStreamStatus', 'Recording', 'InputRecent', 'AudioEvent',
                 'FrameRecord', 'DiagnosticSummary', 'MovieInfo', 'MovieResult', 'MovieRecording'):
        body = re.search(r'struct ' + name + r'\s*\{(.*?)\};', header, re.S).group(1)
        report_records[name] = re.sub(r'\s+', ' ', re.sub(r'//[^\n]*', '', body)).strip()
    identifiers = sorted(set(re.findall(r'=\s*"(PsychMetal:\w+)"', header)))
    calibration = (root / 'PsychMetalCalibration.m').read_text().split('otherwise,error', 1)[0]
    actions = []
    for line in calibration.splitlines():
        if line.strip().startswith('case '):
            actions.extend(re.findall(r"'([a-z]+)'", line))
    assert len(actions) == len(set(actions)), 'Duplicate calibration action'
    imports = {a.name for node in ast.parse((root / 'python/psychmetal/__init__.py').read_text()).body
               if isinstance(node, ast.ImportFrom) and node.module is None for a in node.names}
    assert namespaces.keys() <= imports, 'Public setup namespace no longer imported'
    return dict(contractVersion=1, freeze='0.12.0 API candidate', python=public,
                namespaces=namespaces, matlabCommands=sorted(commands),
                matlabOpenOptions=re.findall(r"'([^']+)'", options),
                matlabCommandHelp=help_text, matlabHelpers=helpers,
                counterparts=mapping, sharedRecipeContract=recipes, schemas=schemas, setupDefaults=setup_defaults, matlabCalibrationActions=sorted(actions),
                reportBackingRecords=report_records, errorWarningIdentifiers=identifiers)
