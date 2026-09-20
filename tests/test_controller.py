from rotation_platform.config import MotionConfig
from rotation_platform.controller import CL01AController
from rotation_platform.platform import RotationPlatform


class FakeSerial:
    def __init__(self, response: bytes = b"") -> None:
        self.is_open = True
        self.response = response
        self.writes: list[bytes] = []
        self.reset_count = 0

    def reset_input_buffer(self) -> None:
        self.reset_count += 1

    def write(self, data: bytes) -> int:
        self.writes.append(data)
        return len(data)

    def flush(self) -> None:
        pass

    def read(self, size: int = 1) -> bytes:
        return self.response[:size]

    def close(self) -> None:
        self.is_open = False


def test_platform_runs_with_configured_speed_and_direction():
    port = FakeSerial()
    controller = CL01AController(serial_port=port)
    platform = RotationPlatform(controller, MotionConfig(speed=45, pulses_per_revolution=3200))
    platform.run()
    assert port.writes == [bytes.fromhex("55 AA 06 09 90 01 00 00 00 C3")]


def test_move_degrees_converts_to_steps():
    port = FakeSerial()
    controller = CL01AController(serial_port=port)
    platform = RotationPlatform(controller, MotionConfig(speed=45, pulses_per_revolution=3200))
    assert platform.move_degrees(90) == 800
    assert port.writes[-1] == bytes.fromhex("55 AA 08 90 01 20 03 00 00 C3")


def test_status_query_and_close():
    port = FakeSerial(bytes.fromhex("00 00 00 2A 00 00 00 20"))
    controller = CL01AController(serial_port=port)
    status = controller.get_status()
    controller.close()
    assert status.position_steps == 42
    assert port.writes == [bytes.fromhex("55 AA 0C 00 00 00 00 00 00 C3")]
    assert port.is_open is False
