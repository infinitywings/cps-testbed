"""Print every PLC-Lab MQTT value change, decoded.

Usage:
    uv run python .claude/skills/plclab3d/scripts/mqtt_monitor.py [--host 127.0.0.1] [--seconds N]

PLC-Lab publishes raw binary payloads, topic = [MainTopic]SymbolName:
1 byte = BOOL, 2 bytes = INT (int16), 4 bytes = FLOAT (float32), little-endian.
"""
import argparse
import struct
import sys
import time

import paho.mqtt.client as mqtt


def decode(payload):
    n = len(payload)
    if n == 1:
        return bool(payload[0])
    if n == 2:
        return struct.unpack("<h", payload)[0]
    if n == 4:
        return round(struct.unpack("<f", payload)[0], 4)
    return payload.hex()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--topic", default="#")
    ap.add_argument("--seconds", type=float, default=0, help="stop after N seconds (0 = run until Ctrl+C)")
    args = ap.parse_args()

    last = {}
    t0 = time.time()

    def on_message(client, userdata, msg):
        value = decode(msg.payload)
        if last.get(msg.topic, object()) != value:
            last[msg.topic] = value
            print(f"{time.time() - t0:8.2f}s  {msg.topic} = {value}", flush=True)

    def on_connect(client, userdata, flags, reason_code, properties):
        client.subscribe(args.topic)  # resubscribe after broker restarts

    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.host, args.port)
    client.loop_start()
    try:
        while not args.seconds or time.time() - t0 < args.seconds:
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    client.loop_stop()
    print("FINAL", dict(sorted(last.items())), flush=True)


if __name__ == "__main__":
    sys.exit(main())
