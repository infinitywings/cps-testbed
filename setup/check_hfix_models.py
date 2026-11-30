"""Plan H-fix compile check (no simulation): checkModel on the adopted SLM-2b filling models before and after the
opt-in H-fix parameters, with the same libraries the bounded builder loads. Run inside the OpenModelica distro:

    wsl -d CPS-OpenModelica-1.27.1 --cd <repo> -- /opt/cps-modelica/venv/bin/python setup/check_hfix_models.py --output outputs/<new>

Writes check.mos, omc.log and check_summary.json (equation and variable counts per model) to a fresh folder.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = Path('/opt/cps-modelica/libraries')
SOURCES = ['models/processnet/CPSProcess.mo', 'models/materialflow/CPSWetMaterial.mo', 'models/materialflow/vendor/CPSTraceVessels.mo',
           'models/materialflow/vendor/CPSTraceMachines.mo', 'models/materialflow/CPSWetPump.mo', 'models/materialflow/CPSWetProduction.mo',
           'models/materialflow/CPSWetBuildings.mo', 'models/materialflow/CPSNativeIO.mo', 'models/materialflow/CPSWetDiagnostics.mo',
           'models/materialflow/CPSNativeLine.mo', 'models/materialflow/CPSWetSmoothCheck.mo', 'models/materialflow/CPSWetThermal.mo',
           'models/materialflow/CPSWetSmoothFriction.mo', 'models/materialflow/CPSWetThermalSLM.mo',
           'models/materialflow/CPSWetThermalSLMDual.mo', 'models/materialflow/CPSWetHFix.mo']
MODELS = ['CPSWetThermalSLM.FillingLineInputSLT', 'CPSWetHFix.FillingLineInputSLT',
          'CPSWetThermalSLMDual.DualFillingLineInputSLT', 'CPSWetHFix.DualFillingLineInputSLT']


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--pre-revision', type=Path, help='folder with pre-revision copies of changed sources; H-fix models are skipped')
    a = ap.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(ROOT / 'outputs'):
        raise ValueError('Output must be under outputs/')
    out.mkdir(parents=True, exist_ok=False)
    installed = json.loads((ROOT / 'outputs/modelica_dependencies/buildings_14_0_0/install_verified.json').read_text())
    lines = [f'setModelicaPath({json.dumps(str(LIB))});', f'loadFile({json.dumps(str(LIB / "Complex.mo"))});']
    for name in ('ModelicaServices', 'Modelica'):
        pkg = next(p for p in (LIB / name / 'package.mo', LIB / (name + ' 4.1.0') / 'package.mo') if p.exists())
        lines.append(f'loadFile({json.dumps(str(pkg))});')
    lines.append(f'loadFile({json.dumps(installed["package_path"])});')
    models = MODELS
    for s in SOURCES:
        path = ROOT / s
        if a.pre_revision:
            if s.endswith('CPSWetHFix.mo'):
                continue
            if (a.pre_revision / path.name).exists():
                path = a.pre_revision / path.name
        lines.append(f'loadFile({json.dumps(str(path))});')
    if a.pre_revision:
        models = [m for m in MODELS if not m.startswith('CPSWetHFix.')]
    lines.append('getErrorString();')
    for m in models:
        lines += [f'print("=== {m}\\n");', f'checkModel({m});', 'getErrorString();']
    (out / 'check.mos').write_text('\n'.join(lines) + '\n')
    log = subprocess.run(['omc', str(out / 'check.mos')], cwd=out, capture_output=True, text=True)
    (out / 'omc.log').write_text(log.stdout + log.stderr)
    summary = {}
    for block in (log.stdout).split('=== ')[1:]:
        name = block.split('\n', 1)[0].strip()
        m = re.search(r'has (\d+) equation\(s\) and (\d+) variable\(s\)', block)
        summary[name] = {'equations': int(m.group(1)), 'variables': int(m.group(2))} if m else {'error': block[:2000]}
    (out / 'check_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
