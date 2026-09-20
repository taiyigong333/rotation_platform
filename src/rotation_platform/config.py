"""Configuration loading, validation, and speed-unit conversion."""

from __future__ import annotations

import json
import math
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

MIN_SPEED_HZ = 400
MAX_SPEED_HZ = 40_000


class Direction(StrEnum):
    CLOCKWISE = "clockwise"
    COUNTERCLOCKWISE = "counterclockwise"


class SpeedUnit(StrEnum):
    DEGREES_PER_SECOND = "degrees_per_second"
    RPM = "rpm"
    SECONDS_PER_REVOLUTION = "seconds_per_revolution"
    RADIANS_PER_SECOND = "radians_per_second"


@dataclass(frozen=True)
class SerialConfig:
    port: str = "/dev/ttyUSB0"
    baudrate: int = 115200
    timeout_seconds: float = 0.5

    def __post_init__(self) -> None:
        if not self.port.strip():
            raise ValueError("serial.port 不能为空")
        if self.baudrate != 115200:
            raise ValueError("CL-01A 的 serial.baudrate 必须为 115200")
        if not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("serial.timeout_seconds 必须为正数")


@dataclass(frozen=True)
class MotionConfig:
    direction: Direction = Direction.CLOCKWISE
    speed: float = 45.0
    speed_unit: SpeedUnit = SpeedUnit.DEGREES_PER_SECOND
    pulses_per_revolution: int = 288_000
    clockwise_is_protocol_forward: bool = True

    def __post_init__(self) -> None:
        if not math.isfinite(self.speed) or self.speed <= 0:
            raise ValueError("motion.speed 必须为正数")
        if self.pulses_per_revolution <= 0:
            raise ValueError("motion.pulses_per_revolution 必须为正整数")

    @property
    def speed_hz(self) -> int:
        value = speed_to_hz(self.speed, self.speed_unit, self.pulses_per_revolution)
        if not MIN_SPEED_HZ <= value <= MAX_SPEED_HZ:
            raise ValueError(
                f"换算结果为 {value} 脉冲/秒，超出控制器范围 {MIN_SPEED_HZ}-{MAX_SPEED_HZ} 脉冲/秒"
            )
        return value

    @property
    def protocol_forward(self) -> bool:
        clockwise = self.direction is Direction.CLOCKWISE
        return clockwise == self.clockwise_is_protocol_forward


@dataclass(frozen=True)
class AppConfig:
    serial: SerialConfig
    motion: MotionConfig


def speed_to_hz(speed: float, unit: SpeedUnit, pulses_per_revolution: int) -> int:
    """Convert a user-facing angular speed to the controller pulse frequency."""
    if not math.isfinite(speed) or speed <= 0:
        raise ValueError("速度必须为正数")
    if pulses_per_revolution <= 0:
        raise ValueError("每圈脉冲数必须为正整数")

    if unit is SpeedUnit.DEGREES_PER_SECOND:
        revolutions_per_second = speed / 360.0
    elif unit is SpeedUnit.RPM:
        revolutions_per_second = speed / 60.0
    elif unit is SpeedUnit.SECONDS_PER_REVOLUTION:
        revolutions_per_second = 1.0 / speed
    elif unit is SpeedUnit.RADIANS_PER_SECOND:
        revolutions_per_second = speed / math.tau
    else:  # pragma: no cover - enum prevents this through normal use
        raise ValueError(f"未知速度单位: {unit}")
    return round(revolutions_per_second * pulses_per_revolution)


def hz_to_speed(speed_hz: float, unit: SpeedUnit, pulses_per_revolution: int) -> float:
    """Convert a pulse frequency back to the selected display unit."""
    revolutions_per_second = speed_hz / pulses_per_revolution
    if unit is SpeedUnit.DEGREES_PER_SECOND:
        return revolutions_per_second * 360.0
    if unit is SpeedUnit.RPM:
        return revolutions_per_second * 60.0
    if unit is SpeedUnit.SECONDS_PER_REVOLUTION:
        if revolutions_per_second == 0:
            return math.inf
        return 1.0 / revolutions_per_second
    if unit is SpeedUnit.RADIANS_PER_SECOND:
        return revolutions_per_second * math.tau
    raise ValueError(f"未知速度单位: {unit}")


def _expect_table(data: dict[str, object], key: str) -> dict[str, object]:
    value = data.get(key, {})
    if not isinstance(value, dict):
        raise TypeError(f"[{key}] 必须是 TOML 表")
    return value


def _reject_unknown(table: dict[str, object], allowed: set[str], section: str) -> None:
    unknown = set(table) - allowed
    if unknown:
        names = ", ".join(sorted(unknown))
        raise ValueError(f"[{section}] 包含未知配置项: {names}")


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    try:
        with config_path.open("rb") as stream:
            data = tomllib.load(stream)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"配置文件不存在: {config_path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"TOML 格式错误: {exc}") from exc

    _reject_unknown(data, {"serial", "motion"}, "root")
    serial_data = _expect_table(data, "serial")
    motion_data = _expect_table(data, "motion")
    _reject_unknown(serial_data, {"port", "baudrate", "timeout_seconds"}, "serial")
    _reject_unknown(
        motion_data,
        {
            "direction",
            "speed",
            "speed_unit",
            "pulses_per_revolution",
            "clockwise_is_protocol_forward",
        },
        "motion",
    )

    try:
        serial = SerialConfig(**serial_data)
        motion_values = dict(motion_data)
        if "direction" in motion_values:
            motion_values["direction"] = Direction(motion_values["direction"])
        if "speed_unit" in motion_values:
            motion_values["speed_unit"] = SpeedUnit(motion_values["speed_unit"])
        motion = MotionConfig(**motion_values)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"配置无效: {exc}") from exc
    return AppConfig(serial=serial, motion=motion)


def save_config(config: AppConfig, path: str | Path) -> None:
    """Write the known configuration fields as a compact TOML file."""
    port = json.dumps(config.serial.port, ensure_ascii=False)
    text = (
        "[serial]\n"
        f"port = {port}\n"
        f"baudrate = {config.serial.baudrate}\n"
        f"timeout_seconds = {config.serial.timeout_seconds}\n\n"
        "[motion]\n"
        f'direction = "{config.motion.direction.value}"\n'
        f"speed = {config.motion.speed}\n"
        f'speed_unit = "{config.motion.speed_unit.value}"\n'
        f"pulses_per_revolution = {config.motion.pulses_per_revolution}\n"
        "clockwise_is_protocol_forward = "
        f"{'true' if config.motion.clockwise_is_protocol_forward else 'false'}\n"
    )
    Path(path).write_text(text, encoding="utf-8")
