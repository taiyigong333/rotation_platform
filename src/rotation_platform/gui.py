"""Tk graphical interface for interactive rotation-platform control."""

from __future__ import annotations

import argparse
import queue
import threading
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import messagebox, ttk

from serial.tools import list_ports

from .config import (
    AppConfig,
    Direction,
    MotionConfig,
    SerialConfig,
    SpeedUnit,
    load_config,
    save_config,
)
from .controller import CL01AController
from .platform import RotationPlatform

UNIT_LABELS = {
    SpeedUnit.DEGREES_PER_SECOND: "度/秒 (°/s)",
    SpeedUnit.RPM: "转/分 (rpm)",
    SpeedUnit.SECONDS_PER_REVOLUTION: "秒/圈 (s/rev)",
    SpeedUnit.RADIANS_PER_SECOND: "弧度/秒 (rad/s)",
}
LABEL_TO_UNIT = {label: unit for unit, label in UNIT_LABELS.items()}
STATE_LABELS = {
    0x00: "上电复位",
    0x01: "定量运动",
    0x04: "手动运行",
    0x08: "回零",
    0x20: "停止",
}


class RotationPlatformGUI:
    def __init__(self, root: tk.Tk, config_path: Path) -> None:
        self.root = root
        self.config_path = config_path
        self.controller: CL01AController | None = None
        self.platform: RotationPlatform | None = None
        self.timeout_seconds = 0.5
        self.results: queue.Queue[
            tuple[Callable[[object], None] | None, object, Exception | None]
        ] = queue.Queue()

        self.root.title("旋转平台控制")
        self.root.geometry("620x470")
        self.root.minsize(560, 430)
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self._create_variables()
        self._build()
        self._load_initial_config()
        self._refresh_ports()
        self.root.after(100, self._process_results)

    def _create_variables(self) -> None:
        self.port_var = tk.StringVar(value="/dev/ttyUSB0")
        self.speed_var = tk.StringVar(value="45")
        self.unit_var = tk.StringVar(value=UNIT_LABELS[SpeedUnit.DEGREES_PER_SECOND])
        self.pulses_var = tk.StringVar(value="288000")
        self.direction_var = tk.StringVar(value=Direction.CLOCKWISE.value)
        self.clockwise_forward_var = tk.BooleanVar(value=True)
        self.connection_var = tk.StringVar(value="未连接")
        self.status_var = tk.StringVar(value="就绪")
        self.position_var = tk.StringVar(value="--")
        self.device_state_var = tk.StringVar(value="--")

    def _build(self) -> None:
        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(1, weight=1)

        ttk.Label(outer, text="设备", font=("TkDefaultFont", 13, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 10)
        )
        ttk.Label(outer, text="串口").grid(row=1, column=0, sticky="w", pady=4)
        self.port_box = ttk.Combobox(outer, textvariable=self.port_var)
        self.port_box.grid(row=1, column=1, sticky="ew", padx=(12, 8), pady=4)
        ttk.Button(outer, text="刷新", command=self._refresh_ports).grid(row=1, column=2, pady=4)

        connection = ttk.Frame(outer)
        connection.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(4, 16))
        self.connect_button = ttk.Button(connection, text="连接", command=self._toggle_connection)
        self.connect_button.pack(side="left")
        ttk.Label(connection, textvariable=self.connection_var).pack(side="left", padx=12)

        ttk.Separator(outer).grid(row=3, column=0, columnspan=3, sticky="ew", pady=(0, 14))
        ttk.Label(outer, text="运动参数", font=("TkDefaultFont", 13, "bold")).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(0, 10)
        )
        ttk.Label(outer, text="旋转方向").grid(row=5, column=0, sticky="w", pady=4)
        directions = ttk.Frame(outer)
        directions.grid(row=5, column=1, columnspan=2, sticky="w", padx=(12, 0), pady=4)
        ttk.Radiobutton(
            directions,
            text="顺时针",
            variable=self.direction_var,
            value=Direction.CLOCKWISE.value,
        ).pack(side="left")
        ttk.Radiobutton(
            directions,
            text="逆时针",
            variable=self.direction_var,
            value=Direction.COUNTERCLOCKWISE.value,
        ).pack(side="left", padx=16)

        ttk.Label(outer, text="旋转速度").grid(row=6, column=0, sticky="w", pady=4)
        ttk.Entry(outer, textvariable=self.speed_var).grid(
            row=6, column=1, sticky="ew", padx=(12, 8), pady=4
        )
        ttk.Combobox(
            outer,
            textvariable=self.unit_var,
            values=list(LABEL_TO_UNIT),
            state="readonly",
            width=21,
        ).grid(row=6, column=2, sticky="ew", pady=4)

        ttk.Label(outer, text="每圈脉冲数").grid(row=7, column=0, sticky="w", pady=4)
        ttk.Entry(outer, textvariable=self.pulses_var).grid(
            row=7, column=1, sticky="ew", padx=(12, 8), pady=4
        )
        ttk.Checkbutton(
            outer,
            text="协议正向 = 顺时针",
            variable=self.clockwise_forward_var,
        ).grid(row=7, column=2, sticky="w", pady=4)

        actions = ttk.Frame(outer)
        actions.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(18, 14))
        self.start_button = ttk.Button(
            actions, text="开始旋转", command=self._start, state="disabled"
        )
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(actions, text="停止", command=self._stop, state="disabled")
        self.stop_button.pack(side="left", padx=8)
        self.status_button = ttk.Button(
            actions, text="读取状态", command=self._read_status, state="disabled"
        )
        self.status_button.pack(side="left")
        ttk.Button(actions, text="保存配置", command=self._save).pack(side="right")

        ttk.Separator(outer).grid(row=9, column=0, columnspan=3, sticky="ew", pady=(0, 12))
        ttk.Label(outer, text="位置").grid(row=10, column=0, sticky="w", pady=3)
        ttk.Label(outer, textvariable=self.position_var).grid(
            row=10, column=1, columnspan=2, sticky="w", padx=(12, 0), pady=3
        )
        ttk.Label(outer, text="设备状态").grid(row=11, column=0, sticky="w", pady=3)
        ttk.Label(outer, textvariable=self.device_state_var).grid(
            row=11, column=1, columnspan=2, sticky="w", padx=(12, 0), pady=3
        )
        ttk.Label(outer, textvariable=self.status_var, foreground="#555555").grid(
            row=12, column=0, columnspan=3, sticky="w", pady=(14, 0)
        )

    def _load_initial_config(self) -> None:
        if not self.config_path.exists():
            self.status_var.set(f"配置文件不存在，将使用界面默认值: {self.config_path}")
            return
        try:
            config = load_config(self.config_path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("配置错误", str(exc))
            return
        self.port_var.set(config.serial.port)
        self.timeout_seconds = config.serial.timeout_seconds
        self.speed_var.set(str(config.motion.speed))
        self.unit_var.set(UNIT_LABELS[config.motion.speed_unit])
        self.pulses_var.set(str(config.motion.pulses_per_revolution))
        self.direction_var.set(config.motion.direction.value)
        self.clockwise_forward_var.set(config.motion.clockwise_is_protocol_forward)
        self.status_var.set(f"已加载 {self.config_path}")

    def _config_from_form(self) -> AppConfig:
        motion = MotionConfig(
            direction=Direction(self.direction_var.get()),
            speed=float(self.speed_var.get()),
            speed_unit=LABEL_TO_UNIT[self.unit_var.get()],
            pulses_per_revolution=int(self.pulses_var.get()),
            clockwise_is_protocol_forward=self.clockwise_forward_var.get(),
        )
        _ = motion.speed_hz
        return AppConfig(
            serial=SerialConfig(
                port=self.port_var.get().strip(), timeout_seconds=self.timeout_seconds
            ),
            motion=motion,
        )

    def _refresh_ports(self) -> None:
        ports = [item.device for item in list_ports.comports()]
        self.port_box["values"] = ports
        if ports and self.port_var.get() == "/dev/ttyUSB0" and self.port_var.get() not in ports:
            self.port_var.set(ports[0])

    def _toggle_connection(self) -> None:
        if self.controller is not None:
            self._disconnect()
            return
        try:
            config = self._config_from_form()
        except (KeyError, TypeError, ValueError) as exc:
            messagebox.showerror("参数错误", str(exc))
            return
        self.status_var.set("正在连接...")

        def connect() -> CL01AController:
            return CL01AController(
                config.serial.port,
                baudrate=config.serial.baudrate,
                timeout=config.serial.timeout_seconds,
            )

        def connected(result: object) -> None:
            assert isinstance(result, CL01AController)
            self.controller = result
            self.platform = RotationPlatform(result, config.motion)
            self.connection_var.set(f"已连接 {config.serial.port}")
            self.connect_button.configure(text="断开")
            for button in (self.start_button, self.stop_button, self.status_button):
                button.configure(state="normal")
            self.status_var.set("连接成功")

        self._submit(connect, connected)

    def _disconnect(self) -> None:
        controller = self.controller
        self.controller = None
        self.platform = None
        if controller is not None:
            controller.close()
        self.connection_var.set("未连接")
        self.connect_button.configure(text="连接")
        for button in (self.start_button, self.stop_button, self.status_button):
            button.configure(state="disabled")
        self.status_var.set("已断开")

    def _update_motion(self) -> RotationPlatform:
        if self.controller is None:
            raise RuntimeError("设备未连接")
        config = self._config_from_form()
        self.platform = RotationPlatform(self.controller, config.motion)
        return self.platform

    def _start(self) -> None:
        try:
            platform = self._update_motion()
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            messagebox.showerror("参数错误", str(exc))
            return
        self.status_var.set("正在发送旋转命令...")
        self._submit(platform.run, lambda _: self.status_var.set("正在旋转"))

    def _stop(self) -> None:
        if self.platform is None:
            return
        self.status_var.set("正在发送停止命令...")
        self._submit(self.platform.stop, lambda _: self.status_var.set("已发送停止命令"))

    def _read_status(self) -> None:
        if self.platform is None:
            return
        self.status_var.set("正在读取状态...")

        def show(result: object) -> None:
            status = result
            self.position_var.set(f"{status.position_steps} 脉冲")  # type: ignore[attr-defined]
            state = STATE_LABELS.get(status.work_state, "未知")  # type: ignore[attr-defined]
            self.device_state_var.set(f"{state} (0x{status.work_state:02X})")  # type: ignore[attr-defined]
            self.status_var.set("状态已更新")

        self._submit(self.platform.status, show)

    def _save(self) -> None:
        try:
            config = self._config_from_form()
            save_config(config, self.config_path)
        except (KeyError, OSError, TypeError, ValueError) as exc:
            messagebox.showerror("保存失败", str(exc))
            return
        self.status_var.set(f"配置已保存到 {self.config_path}")

    def _submit(
        self, task: Callable[[], object], callback: Callable[[object], None] | None
    ) -> None:
        def run() -> None:
            try:
                self.results.put((callback, task(), None))
            except Exception as exc:  # noqa: BLE001 - GUI must report worker failures
                self.results.put((callback, None, exc))

        threading.Thread(target=run, daemon=True).start()

    def _process_results(self) -> None:
        try:
            while True:
                callback, result, error = self.results.get_nowait()
                if error is not None:
                    self.status_var.set(f"操作失败: {error}")
                    messagebox.showerror("操作失败", str(error))
                elif callback is not None:
                    callback(result)
        except queue.Empty:
            pass
        self.root.after(100, self._process_results)

    def _close(self) -> None:
        if self.controller is not None:
            try:
                self.controller.stop()
            except OSError:
                pass
            self.controller.close()
        self.root.destroy()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CL-01A 旋转平台 GUI")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    args = parser.parse_args(argv)
    root = tk.Tk()
    RotationPlatformGUI(root, args.config)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
