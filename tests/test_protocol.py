import pytest

from rotation_platform.protocol import (
    continuous_frame,
    decode_status,
    output_frame,
    position_frame,
    status_query_frame,
    stop_frame,
)


def test_continuous_forward_frame_uses_little_endian_speed():
    assert continuous_frame(2400, True) == bytes.fromhex("55 AA 06 09 60 09 00 00 00 C3")


def test_continuous_reverse_frame():
    assert continuous_frame(400, False) == bytes.fromhex("55 AA 06 0A 90 01 00 00 00 C3")


def test_position_frame_encodes_signed_steps():
    assert position_frame(0x08, -2, 400) == bytes.fromhex("55 AA 08 90 01 FE FF FF FF C3")


def test_fixed_frames_are_ten_bytes():
    assert stop_frame() == bytes.fromhex("55 AA 02 00 00 00 00 00 00 C3")
    assert status_query_frame() == bytes.fromhex("55 AA 0C 00 00 00 00 00 00 C3")
    assert output_frame(2, True) == bytes.fromhex("55 AA 0D 02 01 00 00 00 00 C3")


def test_speed_limits_are_enforced():
    with pytest.raises(ValueError):
        continuous_frame(399, True)
    with pytest.raises(ValueError):
        continuous_frame(40_001, True)


def test_decode_status_uses_big_endian_position():
    status = decode_status(bytes.fromhex("FF FF FF FE 00 00 14 20"))
    assert status.position_steps == -2
    assert status.input_bits == 0x14
    assert status.work_state == 0x20
    assert status.speed_hz == pytest.approx(14_745_600 / 65_581)
