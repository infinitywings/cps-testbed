"""Qualify the actual official OpenPLC scan through its Modbus I/O boundary.

Run inside CPS WSL. Owns only its child runtime, never restarts WSL/services.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from sim.native_factory.plc import PLC, INPUTS, ModbusError

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument('--stress-cycles',type=int,default=1000)
    args = parser.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    # A live existing control socket means another runtime owns this distro.
    control = Path("/run/runtime/plc_runtime.socket")
    if control.exists():
        probe = socket.socket(socket.AF_UNIX)
        try:
            probe.connect(str(control))
        except (ConnectionRefusedError, FileNotFoundError):
            pass
        else:
            raise RuntimeError("An existing OpenPLC runtime owns the control socket")
        finally:
            probe.close()
    control.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ | {"LD_LIBRARY_PATH": "/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/lib", "CPS_PLC_PORT": "15202"}
    result, client, process = {"passed": False, "checks": {}}, None, None
    with (out / "runtime.log").open("w") as log:
        try:
            process = subprocess.Popen([ROOT / "external/openplc-runtime/build/plc_main", "--print-logs"],
                                       cwd=args.build.resolve(), env=env, stdout=log, stderr=subprocess.STDOUT)
            deadline = time.monotonic()+30
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"OpenPLC exited {process.returncode}")
                try:
                    status = socket.socket(socket.AF_UNIX)
                    try:
                        status.settimeout(1)
                        status.connect(str(control)); status.sendall(b"STATUS\n")
                        ready = b"STATUS:RUNNING" in status.recv(1024)
                    finally:
                        status.close()
                    if not ready:
                        time.sleep(.1); continue
                    client = PLC(trace=out / "transactions.jsonl")
                    break
                except OSError:
                    time.sleep(.1)
            if client is None:
                raise TimeoutError("OpenPLC I/O server did not start")
            image = dict.fromkeys(INPUTS, 0)
            image.update(spawn_clear_A=1, spawn_clear_B=1, capacity_A=1, capacity_B=1,
                         robot_clear=1, outfeed_clear=1, selected_line=1)
            def scan(**values):
                image.update(values); return client.exchange(image)
            checks = result["checks"]
            first = scan()
            checks["normal_belts_fill_enabled"] = all(first[k] == 1 for k in ("belt_A", "belt_B", "fill_A", "fill_B"))
            stopped = scan(sim_tick=1, pick_A=1, capacity_B=0)
            checks["line_independent_photoeye_and_backpressure"] = stopped["belt_A"] == 0 and stopped["belt_B"] == 1 and stopped["fill_B"] == 0
            empty = scan(sim_tick=2, machine_request=1)
            checks["empty_machine_request_rejected"] = empty["machine_accepted"] == 0 and empty["rejected_requests"] == 1
            scan(sim_tick=3, machine_request=0, machine_present=1)
            accepted = scan(sim_tick=4, machine_request=1)
            checks["seated_released_clear_machine_accepted"] = accepted["machine_accepted"] == 1 and accepted["machine_busy"] == 1
            time.sleep(.5)
            paused = scan()
            checks["wall_clock_does_not_advance_dwell"] = paused["machine_busy"] == 1 and paused["machine_done"] == 0
            for tick in range(5, 34):
                before = scan(sim_tick=tick)
            checks["dwell_not_early"] = before["machine_busy"] == 1 and before["machine_done"] == 0
            done = scan(sim_tick=34)
            checks["dwell_exact_30_simulation_ticks"] = done["machine_busy"] == 0 and done["machine_done"] == 1
            scan(sim_tick=35, machine_present=0, machine_request=0)
            scan(sim_tick=36, machine_present=1, machine_request=1)
            abort = scan(sim_tick=37, robot_clear=0)
            checks["robot_entry_aborts_machine"] = abort["machine_busy"] == 0 and abort["machine_done"] == 0
            safe = scan(sim_tick=38, estop=1)
            latched = scan(sim_tick=39, estop=0)
            checks["estop_latched_outputs_off"] = safe["safe_latched"] == 1 and latched["safe_latched"] == 1 and all(latched[k] == 0 for k in ("fill_A", "fill_B", "belt_A", "belt_B", "grip_permit", "outfeed_permit"))
            reset = scan(sim_tick=40, reset=1)
            checks["explicit_reset_recovers"] = reset["safe_latched"] == 0
            jump = scan(sim_tick=100, reset=0)
            checks["clock_discontinuity_fails_safe"] = jump["safe_latched"] == 1
            try:
                client.write(64, [99])
            except ModbusError:
                checks["output_register_write_rejected"] = True
            else:
                checks["output_register_write_rejected"] = False
            scan(sim_tick=101,reset=1,machine_request=0,machine_present=0,holding=0,robot_clear=1)
            coherent=True
            for i in range(args.stress_cycles):
                tick=102+i
                observed=scan(sim_tick=tick%65536,reset=0,pick_A=i%2,pick_B=(i//2)%2,
                    spawn_clear_A=(i//4)%2,capacity_A=(i//8)%2,spawn_clear_B=1,capacity_B=1)
                expected={'belt_A':1-image['pick_A'],'belt_B':1-image['pick_B'],
                          'fill_A':image['spawn_clear_A']*image['capacity_A'],'fill_B':1,'clock_echo':tick%65536}
                coherent &= all(observed[k]==v for k,v in expected.items())
                if not coherent:break
            checks['completed_scan_image_coherence_stress']=coherent and i+1==args.stress_cycles
            result['coherence_stress_transactions']=i+1
            result["passed"] = all(checks.values())
        except Exception as exc:
            result["error"] = repr(exc)
        finally:
            if client:
                client.close()
            if process and process.poll() is None:
                process.terminate(); process.wait(timeout=20)
            result["runtime_exit"] = process.returncode if process else None
            (out / "result.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
