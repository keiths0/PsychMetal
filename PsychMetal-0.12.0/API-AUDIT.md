# Public API audit — 0.12.0 candidate

18 October 2026. Scope: the Python public exports, MATLAB/Octave dispatcher,
standalone calibration/preflight/statistics helpers, shared recipe validation,
report records and cross-language conventions. Published 0.11.0 was not edited.
No native rendering or presentation algorithm changed in this audit.

## Findings resolved

| Finding | Resolution |
| --- | --- |
| Python image documentation promised no copies | Document GPU-owned upload storage and possible CPU layout/type conversion |
| Setup namespaces exposed imported utility names without a public boundary | Explicit `__all__` lists; 7 calibration and 4 readiness functions |
| Profile schema version could be a one-element array or non-JSON NumPy scalar | Require a numeric scalar equal to 1; normalize output to Python integer 1 |
| Readiness accepted malformed nested metadata until incidental attribute errors | Explicit validation; preserve native closed-audio `info=None` |
| Readiness retained caller-owned mutable environment/status objects | Copy report inputs so historical snapshots do not change later |
| Render-dimension validation differed between front ends | Require positive finite whole scalar dimensions |
| Python statistics silently truncated fractional discard counts | Reject fractional, negative, nonfinite and logical discard values in both front ends |
| Statistics accepted zero as a confirmed presentation timestamp | Require positive finite timestamps in both front ends |
| Inconsistent history lengths and row/column orientation | Validate lengths and normalize presentation vectors |
| Duplicate timestamps could divide by zero in Python's achieved rate | Return unknown achieved rate for nonpositive mean intervals |
| NumPy/MATLAB half-refresh rounding differed | Match MATLAB's ties-away-from-zero gap rounding |

## Freeze and verification

API-CONTRACT.json records 130 top-level Python exports (including the exception),
122 MATLAB/Octave commands, 11 setup functions, all counterpart mappings,
parameter/default declarations, help, recipe options/defaults, schema fields,
report backing records and native error/warning identifiers. Intentional
cross-language differences are documented in API-FREEZE.md. (November 2026:
135 and 127, after the additive PROPixx commands; see API-FREEZE.md.)

The freeze test checks declarations without a native import; mutation fixtures
verify detection of parameter/default/export changes. Boundary regressions run
actual Python helper bodies and Octave helpers. Existing front-end tests exercise
real Python/MEX bindings against a scripted native engine. The broader runner
also checks shared/native boundaries, SDK compilation, lifetimes and concurrency.
See VALIDATION.md for the result and explicit exclusions of the final run.

This is an API compatibility audit and candidate freeze, not proof that every
behavioral path is correct or optimal. It does not establish physical onset
accuracy, throughput on a particular display, or clean-install/phone acceptance.
Maintain the freeze through those validation steps; do not add new API features
or regenerate the baseline without a compatibility review.
