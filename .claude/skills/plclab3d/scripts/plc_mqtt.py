"""Soft PLC for PLC-Lab 3D Studio over MQTT.

Reads the project's station0.symbols.csv, subscribes to every input (I...),
runs a user program cyclically and publishes every output (Q...).

Usage:
    uv run python .claude/skills/plclab3d/scripts/plc_mqtt.py \
        --symbols <project>/station0.symbols.csv --program <my_program.py> [--seconds N]

The program module defines:
    def setup(st): ...                      # optional, called once
    def cycle(i, o, st, dt): ...            # called every --cycle-ms
i  : read-only inputs  (i.S1, i.B1 ...)  values from the simulation
o  : outputs           (o.M1 = True ...) published after each cycle
st : free-form state object (st.step, st.count ...); st.t = seconds since start
     st.rising("S1") / st.falling("B1") detect edges on inputs

Wire format (MHJ PLC-Lab, MQTT device): topic = [MainTopic]Symbol,
payload BOOL = 1 byte, INT = int16 2 bytes, FLOAT = float32 4 bytes, little-endian.
"""
import argparse
import csv
import importlib.util
import struct
import sys
import time
import types

import paho.mqtt.client as mqtt

FORMATS = {"bool": "<?", "byte": "<B", "int": "<h", "int16": "<h", "word": "<H",
           "float": "<f", "real": "<f"}
DEFAULTS = {"<?": False, "<f": 0.0}


def load_symbols(path):
    inputs, outputs = {}, {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 3 or not row[0].strip():
                continue
            addr, name, typ = row[0].strip().upper(), row[1].strip(), row[2].strip().lower()
            fmt = FORMATS.get(typ)
            if fmt is None:
                print(f"skip {name}: unsupported type {typ}")
                continue
            if addr.startswith(("I", "E")):      # E = German "Eingang"
                inputs[name] = fmt
            elif addr.startswith(("Q", "A")):    # A = German "Ausgang"
                outputs[name] = fmt
    return inputs, outputs


class State(types.SimpleNamespace):
    def __init__(self, inputs):
        super().__init__()
        self._inputs = inputs
        self._prev = {}

    def rising(self, name):
        return bool(getattr(self._inputs, name)) and not self._prev.get(name, False)

    def falling(self, name):
        return not getattr(self._inputs, name) and self._prev.get(name, False)

    def _latch(self):
        self._prev = dict(vars(self._inputs))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", required=True)
    ap.add_argument("--program", required=True)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--main-topic", default="", help="only if 'UseMainTopic' is ticked in PLC-Lab")
    ap.add_argument("--cycle-ms", type=float, default=20)
    ap.add_argument("--seconds", type=float, default=0, help="stop after N seconds (0 = until Ctrl+C)")
    ap.add_argument("--log", action="store_true", help="print every I/O change")
    args = ap.parse_args()

    in_fmt, out_fmt = load_symbols(args.symbols)
    spec = importlib.util.spec_from_file_location("plc_program", args.program)
    prog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prog)

    i = types.SimpleNamespace(**{n: DEFAULTS.get(f, 0) for n, f in in_fmt.items()})
    o = types.SimpleNamespace(**{n: DEFAULTS.get(f, 0) for n, f in out_fmt.items()})
    st = State(i)
    st.t = 0.0
    received = set()

    def on_connect(client, userdata, flags, reason_code, properties):
        for name in in_fmt:
            client.subscribe(args.main_topic + name)

    def on_message(client, userdata, msg):
        name = msg.topic[len(args.main_topic):]
        fmt = in_fmt.get(name)
        if fmt and len(msg.payload) == struct.calcsize(fmt):
            value = struct.unpack(fmt, msg.payload)[0]
            if args.log and getattr(i, name) != value:
                print(f"{st.t:7.2f}s  IN  {name} = {value}", flush=True)
            setattr(i, name, value)
            received.add(name)

    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.host, args.port)
    client.loop_start()
    print(f"inputs  {list(in_fmt)}\noutputs {list(out_fmt)}\nrunning {args.program}, Ctrl+C to stop", flush=True)

    if hasattr(prog, "setup"):
        prog.setup(st)
    last_out = {}
    t0 = last = time.perf_counter()
    try:
        while not args.seconds or st.t < args.seconds:
            now = time.perf_counter()
            st.t, dt, last = now - t0, now - last, now
            prog.cycle(i, o, st, dt)
            st._latch()
            for name, fmt in out_fmt.items():
                value = getattr(o, name)
                client.publish(args.main_topic + name, struct.pack(fmt, value))
                if args.log and last_out.get(name) != value:
                    print(f"{st.t:7.2f}s  OUT {name} = {value}", flush=True)
                last_out[name] = value
            time.sleep(max(0.0, args.cycle_ms / 1000 - (time.perf_counter() - now)))
    except KeyboardInterrupt:
        pass
    finally:
        for name, fmt in out_fmt.items():   # leave the plant in a safe state
            client.publish(args.main_topic + name, struct.pack(fmt, DEFAULTS.get(fmt, 0)))
        time.sleep(0.2)
        client.loop_stop()
        missing = set(in_fmt) - received
        summary = {k: v for k, v in vars(st).items() if not k.startswith("_") and k != "t"}
        print(f"stopped after {st.t:.1f}s; state {summary}"
              + (f"; never received {sorted(missing)}" if missing else ""), flush=True)


if __name__ == "__main__":
    sys.exit(main())
