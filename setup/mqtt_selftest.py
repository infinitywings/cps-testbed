"""Broker self-test for verify.ps1: binary PLC-Lab-style payloads over IPv4 and IPv6.

Usage: .venv/Scripts/python.exe -I setup/mqtt_selftest.py --port 18830

PLC-Lab connects to "localhost", which it resolves to ::1, so the broker must
answer on both 127.0.0.1 and ::1. A BOOL and a FLOAT are published on one
connection and must arrive, decoded, on a subscriber on the other.
"""
import argparse
import struct
import sys
import threading

import paho.mqtt.client as mqtt


def client(host, port):
    c = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    c.connect(host, port)
    c.loop_start()
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=1883)
    args = ap.parse_args()

    sent = {"selftest/B1": struct.pack("<?", True), "selftest/Level": struct.pack("<f", 0.75)}
    got, done = {}, threading.Event()

    def on_message(c, u, msg):
        got[msg.topic] = msg.payload
        if len(got) == len(sent):
            done.set()

    try:
        sub = client("::1", args.port)
        pub = client("127.0.0.1", args.port)
    except OSError as e:
        print(f"MQTT FAIL: cannot connect on both ::1 and 127.0.0.1 port {args.port} ({e})")
        return 1
    sub.on_message = on_message
    sub.subscribe("selftest/#")
    threading.Event().wait(0.5)
    for topic, payload in sent.items():
        pub.publish(topic, payload)
    ok = done.wait(5) and got == sent
    for c in (sub, pub):
        c.loop_stop()
        c.disconnect()
    if ok:
        print(f"MQTT OK: B1={struct.unpack('<?', got['selftest/B1'])[0]} "
              f"Level={struct.unpack('<f', got['selftest/Level'])[0]:.2f} via ::1 and 127.0.0.1")
        return 0
    print(f"MQTT FAIL: received {got}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
