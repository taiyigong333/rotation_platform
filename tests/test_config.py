import math

import pytest

from rotation_platform.config import (
    Direction,
    MotionConfig,
    SpeedUnit,
    load_config,
    speed_to_hz,
)


@pytest.mark.parametrize(
    ("speed", "unit"),
    [
        (45.0, SpeedUnit.DEGREES_PER_SECOND),
        (7.5, SpeedUnit.RPM),
        (8.0, SpeedUnit.SECONDS_PER_REVOLUTION),
        (math.tau / 8, SpeedUnit.RADIANS_PER_SECOND),
    ],
)
def test_supported_units_convert_to_same_frequency(speed, unit):
    assert speed_to_hz(speed, unit, 3200) == 400


def test_calibrated_platform_default_speed():
    motion = MotionConfig()
    assert motion.pulses_per_revolution == 288_000
    assert motion.speed_hz == 36_000


def test_direction_mapping_can_be_reversed():
    normal = MotionConfig(
        direction=Direction.CLOCKWISE,
        speed=45,
        pulses_per_revolution=3200,
    )
    reversed_wiring = MotionConfig(
        direction=Direction.CLOCKWISE,
        speed=45,
        pulses_per_revolution=3200,
        clockwise_is_protocol_forward=False,
    )
    assert normal.protocol_forward is True
    assert reversed_wiring.protocol_forward is False


def test_frequency_outside_device_range_is_rejected():
    motion = MotionConfig(speed=1, pulses_per_revolution=3200)
    with pytest.raises(ValueError, match="超出控制器范围"):
        _ = motion.speed_hz


def test_load_config(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        """
[serial]
port = "/dev/test"
baudrate = 115200
timeout_seconds = 1.0

[motion]
direction = "counterclockwise"
speed = 8
speed_unit = "seconds_per_revolution"
pulses_per_revolution = 3200
clockwise_is_protocol_forward = true
""",
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.motion.direction is Direction.COUNTERCLOCKWISE
    assert config.motion.speed_hz == 400


def test_unknown_config_key_is_rejected(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("[motion]\nspeed = 10\n typo = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="未知配置项: typo"):
        load_config(path)
