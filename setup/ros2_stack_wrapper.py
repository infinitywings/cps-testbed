"""Run sim/materialflow/native_robot_cycle.py unchanged under a chosen in-process ROS2 library stack (startup A/B probe,
docs/PLAN_NEXT_STEPS_20261109_EN.md, "Startup-crash investigation"). Development diagnostic, not part of any frozen run.

--stack pixi   the environment as the cycle runs today (RoboStack libraries in the pixi env's Library\\bin win by name);
--stack isaac  Isaac Sim's bundled jazzy prefixes (isaacsim.ros2.control/jazzy, then isaacsim.ros2.core/jazzy) are put
               first on PATH and AMENT_PREFIX_PATH inside this process before Kit starts, so the in-process
               ros2_control host runs against the controller_manager/hardware_interface it was built with.
Both arms record the module paths actually loaded once the ROS2 startup reaches 'activated' (loaded_modules.json).
"""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import runpy
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
CYCLE = ROOT / 'sim/materialflow/native_robot_cycle.py'


def loaded_modules():
    psapi, kernel = ctypes.WinDLL('psapi'), ctypes.WinDLL('kernel32')
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.EnumProcessModules.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.HMODULE), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    psapi.GetModuleFileNameExW.argtypes = [wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    process = kernel.GetCurrentProcess()
    modules = (wintypes.HMODULE * 4096)(); needed = wintypes.DWORD()
    psapi.EnumProcessModules(process, modules, ctypes.sizeof(modules), ctypes.byref(needed))
    out = []
    for i in range(needed.value // ctypes.sizeof(wintypes.HMODULE)):
        buf = ctypes.create_unicode_buffer(1024)
        psapi.GetModuleFileNameExW(process, modules[i], buf, 1024)
        out.append(buf.value)
    return out


def watch(output, stack, environment):
    startup = output / 'ros2_control_startup.json'
    while True:
        try:
            if any(s['stage'] == 'activated' for s in json.loads(startup.read_text())['stages']):
                break
        except Exception:
            pass
        time.sleep(.2)
    (output / 'loaded_modules.json').write_text(json.dumps({'stack': stack, 'environment': environment,
                                                            'modules': loaded_modules()}, indent=1), encoding='utf-8')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--stack', choices=('pixi', 'isaac'), required=True)
    p.add_argument('cycle_args', nargs=argparse.REMAINDER)
    a = p.parse_args(); args = [x for x in a.cycle_args if x != '--']
    output = Path(args[args.index('--output') + 1]).resolve()
    if a.stack == 'isaac':
        exts = Path(sys.prefix) / 'Lib/site-packages/isaacsim/exts'
        prefixes = [exts / 'isaacsim.ros2.control/jazzy', exts / 'isaacsim.ros2.core/jazzy']
        for d in prefixes:
            if not (d / 'lib').is_dir():
                raise FileNotFoundError(d / 'lib')
        os.environ['PATH'] = os.pathsep.join([str(d / 'lib') for d in prefixes] + [os.environ.get('PATH', '')])
        os.environ['AMENT_PREFIX_PATH'] = os.pathsep.join([str(d) for d in prefixes] + [os.environ.get('AMENT_PREFIX_PATH', '')])
    environment = {k: os.environ.get(k, '').split(os.pathsep)[:6] for k in ('PATH', 'AMENT_PREFIX_PATH')}
    threading.Thread(target=watch, args=(output, a.stack, environment), daemon=True).start()
    sys.argv = [str(CYCLE)] + args
    runpy.run_path(str(CYCLE), run_name='__main__')


if __name__ == '__main__':
    main()
