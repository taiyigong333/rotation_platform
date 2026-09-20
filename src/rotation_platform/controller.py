"""Thread-safe serial controller for CL-01A hardware."""

from __future__ import annotations

import threading
from types import TracebackType
from typing import Protocol, Self

import serial

from .protocol import (
    ControllerStatus,
    continuous_frame,
    decode_status,
    mechanical_home_frame,
    output_frame,
    position_frame,
    status_query_frame,
    stop_frame,
)


class SerialPort(Protocol):
    is_open: bool

    def reset_input_buffer(self) -> None: ...

    def write(self, data: bytes) -> int: ...

    def flush(self) -> None: ...

    def read(self, size: int = 1) -> bytes: ...

    def close(self) -> None: ...


class CL01AController:
    """CL-01A controller. ``stop`` is a protocol pause, not a hardware E-stop."""

    def __init__(
        self,
        port: str | None = None,
        *,
        baudrate: int = 115200,
        timeout: float = 0.5,
        serial_port: SerialPort | None = None,
    ) -> None:
        if serial_port is None:
            if port is None:
                raise ValueError("必须提供 port 或 serial_port")
            serial_port = serial.Serial(
                port=port,
                baudrate=baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=timeout,
                write_timeout=timeout,
            )
        self._serial = serial_port
        self._lock = threading.RLock()

    @property
    def is_open(self) -> bool:
        return self._serial.is_open

    def close(self) -> None:
        with self._lock:
            if self._serial.is_open:
                self._serial.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _write_frame(self, frame: bytes, *, clear_input: bool = True) -> None:
        if len(frame) != 10:
            raise ValueError(f"命令帧必须为 10 字节，实际为 {len(frame)} 字节")
        with self._lock:
            if clear_input:
                self._serial.reset_input_buffer()
            written = self._serial.write(frame)
            if written != len(frame):
                raise OSError(f"串口写入不完整: {written}/{len(frame)} 字节")
            self._serial.flush()

    def run_continuous(self, speed_hz: int, forward: bool = True) -> None:
        self._write_frame(continuous_frame(speed_hz, forward))

    def stop(self) -> None:
        self._write_frame(stop_frame())

    def move_relative(self, steps: int, speed_hz: int) -> None:
        self._write_frame(position_frame(0x08, steps, speed_hz))

    def move_absolute(self, target_steps: int, speed_hz: int) -> None:
        self._write_frame(position_frame(0x07, target_steps, speed_hz))

    def home_program_zero(self, speed_hz: int) -> None:
        self.move_absolute(0, speed_hz)

    def home_mechanical_zero(self, speed_hz: int, forward: bool = True) -> None:
        self._write_frame(mechanical_home_frame(speed_hz, forward))

    def set_output(self, port: int, enabled: bool) -> None:
        self._write_frame(output_frame(port, enabled))

    def get_status(self) -> ControllerStatus:
        with self._lock:
            self._serial.reset_input_buffer()
            self._write_frame(status_query_frame(), clear_input=False)
            data = self._serial.read(8)
        if len(data) != 8:
            raise TimeoutError(f"状态读取超时: 期望 8 字节，实际收到 {len(data)} 字节")
        return decode_status(data)
