"""Degree-based application service built on the low-level controller."""

from __future__ import annotations

from .config import MotionConfig
from .controller import CL01AController, ControllerStatus


class RotationPlatform:
    def __init__(self, controller: CL01AController, motion: MotionConfig) -> None:
        self.controller = controller
        self.motion = motion

    def run(self) -> None:
        self.controller.run_continuous(self.motion.speed_hz, self.motion.protocol_forward)

    def stop(self) -> None:
        self.controller.stop()

    def move_degrees(self, degrees: float) -> int:
        steps = round(degrees / 360.0 * self.motion.pulses_per_revolution)
        if steps == 0 and degrees != 0:
            raise ValueError("目标角度小于一个脉冲，无法执行")
        self.controller.move_relative(steps, self.motion.speed_hz)
        return steps

    def status(self) -> ControllerStatus:
        return self.controller.get_status()
