"""Wire-level Modbus/TCP client for the actual IEC soft-PLC program."""
from __future__ import annotations
import json
from pathlib import Path
import socket
import struct
import time

INPUTS = ("sim_tick", "estop", "spawn_clear_A", "spawn_clear_B", "pick_A", "pick_B", "holding",
          "machine_present", "robot_clear", "machine_request", "reset", "capacity_A", "capacity_B",
          "selected_line", "outfeed_clear")
OUTPUTS = ("ack", "fill_A", "fill_B", "belt_A", "belt_B", "grip_permit", "machine_accepted",
           "machine_busy", "machine_done", "rejected_requests", "safe_latched", "clock_echo", "outfeed_permit")

class ModbusError(RuntimeError):
    pass

class PLC:
    def __init__(self, host="127.0.0.1", port=15202, trace: Path | None = None, timeout=5.):
        self.socket = socket.create_connection((host, port), timeout=timeout)
        self.socket.settimeout(timeout)
        self.transaction = self.sequence = 0
        self.trace = trace.open("w", encoding="utf-8", buffering=1) if trace else None

    def _read(self, size):
        result = b""
        while len(result) < size:
            block = self.socket.recv(size-len(result))
            if not block:
                raise EOFError("PLC Modbus connection closed")
            result += block
        return result

    def request(self, pdu):
        self.transaction = (self.transaction+1) & 65535
        self.socket.sendall(struct.pack(">HHHB", self.transaction, 0, len(pdu)+1, 1)+pdu)
        transaction, protocol, size, unit = struct.unpack(">HHHB", self._read(7))
        if (transaction, protocol, unit) != (self.transaction, 0, 1) or not 2 <= size <= 254:
            raise ModbusError("Invalid MBAP response")
        reply = self._read(size-1)
        if reply[0] & 128:
            raise ModbusError(f"Modbus exception function={reply[0]&127} code={reply[1]}")
        if reply[0] != pdu[0]:
            raise ModbusError("Wrong Modbus function")
        return reply

    def read(self, address, count):
        reply = self.request(struct.pack(">BHH", 3, address, count))
        if len(reply) != 2+2*count or reply[1] != 2*count:
            raise ModbusError("Wrong register response length")
        return list(struct.unpack(">"+"H"*count, reply[2:]))

    def write(self, address, values):
        if any(type(v) is not int or not 0 <= v <= 65535 for v in values):
            raise ValueError("Unsigned 16-bit registers required")
        pdu = struct.pack(">BHHB", 16, address, len(values), len(values)*2)+struct.pack(">"+"H"*len(values), *values)
        reply = self.request(pdu)
        if reply != pdu[:5]:
            raise ModbusError("Wrong write acknowledgement")

    def exchange(self, image, timeout=5.):
        if set(image) != set(INPUTS):
            raise ValueError(f"PLC I/O image mismatch: {set(image)^set(INPUTS)}")
        self.sequence = self.sequence % 65535+1
        self.write(0, [self.sequence]+[int(image[name]) for name in INPUTS])
        deadline = time.monotonic()+timeout
        while True:
            outputs = dict(zip(OUTPUTS, self.read(64, len(OUTPUTS))))
            if outputs["ack"] == self.sequence:
                if outputs["clock_echo"] != image["sim_tick"]:
                    if self.trace:self.trace.write(json.dumps({'sequence':self.sequence,'input':image,'output':outputs,'protocol_status':'inconsistent_snapshot'})+'\n')
                    raise RuntimeError("PLC acknowledged a different simulation tick")
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("PLC did not acknowledge the committed sensor image")
            time.sleep(.002)
        if self.trace:
            self.trace.write(json.dumps({"sequence": self.sequence, "input": image, "output": outputs})+"\n")
        return outputs

    def close(self):
        self.socket.close()
        if self.trace:
            self.trace.close()
