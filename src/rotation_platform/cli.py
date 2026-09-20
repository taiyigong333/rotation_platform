"""Command-line interface for the rotation platform."""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

from serial.tools import list_ports

from .config import load_config
from .controller import CL01AController
from .platform import RotationPlatform


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CL-01A 旋转平台控制")
    parser.add_argument("--config", type=Path, default=Path("config.toml"), help="TOML 配置文件")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("validate", help="校验配置并显示换算后的脉冲频率")
    subparsers.add_parser("run", help="按配置连续旋转，按 Ctrl+C 停止")
    subparsers.add_parser("stop", help="向控制器发送停止命令")
    subparsers.add_parser("status", help="读取控制器状态")
    move = subparsers.add_parser("move", help="相对旋转指定角度")
    move.add_argument("degrees", type=float, help="角度，负值表示反方向")
    subparsers.add_parser("list-ports", help="列出可用串口")
    subparsers.add_parser("gui", help="启动图形界面")
    return parser


def _open_platform(config_path: Path) -> tuple[CL01AController, RotationPlatform]:
    config = load_config(config_path)
    controller = CL01AController(
        config.serial.port,
        baudrate=config.serial.baudrate,
        timeout=config.serial.timeout_seconds,
    )
    return controller, RotationPlatform(controller, config.motion)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "list-ports":
            ports = list(list_ports.comports())
            if not ports:
                print("未发现串口")
            for item in ports:
                print(f"{item.device}\t{item.description}")
            return 0

        if args.command == "gui":
            from .gui import main as gui_main

            return gui_main(["--config", str(args.config)])

        if args.command == "validate":
            config = load_config(args.config)
            print(f"配置有效；控制器速度: {config.motion.speed_hz} 脉冲/秒")
            return 0

        controller, platform = _open_platform(args.config)
        with controller:
            if args.command == "run":
                platform.run()
                print("转台正在连续旋转；按 Ctrl+C 停止。")
                try:
                    threading.Event().wait()
                except KeyboardInterrupt:
                    platform.stop()
                    print("已发送停止命令。")
            elif args.command == "stop":
                platform.stop()
                print("已发送停止命令。")
            elif args.command == "move":
                steps = platform.move_degrees(args.degrees)
                print(f"已发送相对移动命令: {args.degrees:g}° ({steps} 脉冲)")
            elif args.command == "status":
                status = platform.status()
                speed = "不可用" if status.speed_hz is None else f"{status.speed_hz:.1f} Hz"
                print(f"位置: {status.position_steps} 脉冲")
                print(f"速度: {speed}")
                print(f"输入位: 0b{status.input_bits:08b}")
                print(f"工作状态: 0x{status.work_state:02X}")
        return 0
    except (FileNotFoundError, OSError, TimeoutError, TypeError, ValueError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
