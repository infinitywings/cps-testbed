"""Owned child cleanup remains mandatory when graceful ROS shutdown fails."""
import subprocess
import json
import os

def assert_no_owned_controller(root):
    """Fail before warmup if a prior task-owned manager still serves this cell."""
    if os.name!='nt':return
    command="Get-CimInstance Win32_Process -Filter \"Name='ros2_control_node.exe'\" | Select-Object ProcessId,CommandLine | ConvertTo-Json -Depth 3"
    output=subprocess.check_output(['powershell','-NoProfile','-Command',command],text=True,timeout=20).strip()
    records=json.loads(output) if output else []
    if isinstance(records,dict):records=[records]
    prefix=str(root.resolve()).replace('\\','/').casefold()+'/outputs/'
    owned=[r['ProcessId'] for r in records if prefix in (r.get('CommandLine') or '').replace('\\','/').casefold() and '__ns:=/cps_cell' in (r.get('CommandLine') or '')]
    if owned:raise RuntimeError('Prior task-owned controller manager still running: '+str(owned))

def stop_owned_controller(process, graceful, timeout=20):
    result={'completed_cleanup':False}
    try:
        graceful()
    except Exception as exc:
        result['cleanup_error']=repr(exc)
    finally:
        if process.poll() is None:
            try:process.terminate()
            except OSError:
                if process.poll() is None:raise
        try:
            result['controller_exit_after_unload']=process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill();result['controller_exit_after_unload']=process.wait(timeout=timeout)
            result['forced_kill_after_timeout']=True
        result['completed_cleanup']=process.poll() is not None
    return result
