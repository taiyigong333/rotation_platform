"""Pure CL-01A command-frame encoding and status decoding."""

from __future__ import annotations

import struct
from dataclasses import dataclass

HEADER = b"\x55\xaa"
TAIL = b"\xc3"
MIN_SPEED_HZ = 400
MAX_SPEED_HZ = 40_000


@dataclass(frozen=True)
class ControllerStatus:
    position_steps: int
    speed_hz: float | None
    input_bits: int
    work_state: int


def _check_speed(speed_hz: int) -> None:
    if isinstance(speed_hz, bool) or not isinstance(speed_hz, int):
        raise TypeError("speed_hz 必须为整数")
    if not MIN_SPEED_HZ <= speed_hz <= MAX_SPEED_HZ:
        raise ValueError(f"speed_hz 必须位于 {MIN_SPEED_HZ}-{MAX_SPEED_HZ}")


def continuous_frame(speed_hz: int, forward: bool) -> bytes:
    _check_speed(speed_hz)
    direction = 0x09 if forward else 0x0A
    return HEADER + bytes((0x06, direction)) + struct.pack("<H", speed_hz) + bytes(3) + TAIL


def stop_frame() -> bytes:
    return HEADER + b"\x02" + bytes(6) + TAIL


def status_query_frame() -> bytes:
    return HEADER + b"\x0c" + bytes(6) + TAIL


def position_frame(command: int, position_steps: int, speed_hz: int) -> bytes:
    _check_speed(speed_hz)
    if command not in (0x07, 0x08):
        raise ValueError("位置命令只能是绝对定位 0x07 或相对移动 0x08")
    if not -(2**31) <= position_steps <= 2**31 - 1:
        raise ValueError("位置超出 32 位有符号整数范围")
    return (
        HEADER
        + bytes((command,))
        + struct.pack("<H", speed_hz)
        + struct.pack("<i", position_steps)
        + TAIL
    )


def mechanical_home_frame(speed_hz: int, forward: bool) -> bytes:
    _check_speed(speed_hz)
    direction = 0x09 if forward else 0x0A
    return HEADER + bytes((0x0B, direction)) + struct.pack("<H", speed_hz) + bytes(3) + TAIL


def output_frame(port: int, enabled: bool) -> bytes:
    if port not in (1, 2):
        raise ValueError("port 只能为 1 或 2")
    return HEADER + bytes((0x0D, port, int(enabled))) + bytes(4) + TAIL


def decode_status(data: bytes) -> ControllerStatus:
    if len(data) != 8:
        raise ValueError(f"状态数据必须为 8 字节，实际为 {len(data)} 字节")
    position_steps = struct.unpack(">i", data[:4])[0]
    timer = int.from_bytes(data[4:6], byteorder="big")
    denominator = 65_535 + 46 - timer
    speed_hz = 14_745_600 / denominator if denominator > 0 else None
    return ControllerStatus(position_steps, speed_hz, data[6], data[7])
