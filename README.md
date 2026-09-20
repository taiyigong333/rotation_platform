# CL-01A 旋转平台控制器

面向 Linux 的 CL-01A 单轴旋转平台控制程序。项目提供 TOML 配置、命令行和 Tk 图形界面，可按顺/逆时针方向连续旋转，也可按角度相对移动和读取控制器状态。

> `停止` 使用的是 CL-01A 协议中的暂停命令，不能替代硬件急停。首次接入必须先确认机械限位和急停有效，并以最低速度、小角度验证实际方向。

## 功能

- 通过 `config.toml` 设置串口、旋转方向、速度和每圈脉冲数。
- 速度支持度/秒、转/分、秒/圈和弧度/秒。
- GUI 支持串口发现、连接/断开、开始、停止、状态读取和配置保存。
- CLI 支持连续运行、停止、按角度移动、读取状态和配置校验。
- 协议编码、单位换算和控制流程具有离线测试，不需要连接实物即可运行测试。

## 项目结构

```text
.
├── config.example.toml        # 配置模板
├── pyproject.toml             # uv/Python 项目定义
├── docs/
│   ├── serial-interface-guide.md     # 串口查找与验证
│   ├── config-reference.md           # 配置参数完整说明
│   └── usb-serial-troubleshooting.md # USB 串口故障排查
├── src/rotation_platform/
│   ├── config.py              # TOML 配置与速度换算
│   ├── protocol.py            # CL-01A 帧编码/状态解码
│   ├── controller.py          # 串口控制器
│   ├── platform.py            # 角度级控制接口
│   ├── cli.py                 # 命令行
│   └── gui.py                 # Tk GUI
├── tests/                     # 自动测试
└── CL-01指令集说明.txt         # 设备协议资料
```

## 硬件准备

连接链路：

```text
Linux 主机 -> USB-RS232 适配器 -> CL-01A DB9 -> 步进驱动器 -> 旋转平台
```

必须使用 RS-232 电平适配器，不能使用 USB-TTL 模块。控制器串口参数固定为 `115200 / 8N1 / 无流控`。

插入适配器后查看设备：

```bash
ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null
```

若当前用户没有串口权限，可加入 `dialout` 组，然后注销并重新登录：

```bash
sudo usermod -aG dialout "$USER"
```

## 使用 uv 安装

要求 Python 3.11 或更高版本，并已安装 `uv`。

```bash
uv sync
cp config.example.toml config.toml
```

`uv sync` 会创建 `.venv` 并安装运行及开发依赖。无需手动激活虚拟环境，后续命令使用 `uv run` 即可。

若系统未安装 Tk，GUI 会提示找不到 `tkinter`。Ubuntu/Debian 可安装对应 Python 版本的 Tk 包，例如：

```bash
sudo apt install python3-tk
```

## 配置

详细资料：

- [串口接口查找与验证](./docs/serial-interface-guide.md)：识别 `/dev/ttyUSB*`、稳定设备路径、权限和连接验证。
- [配置参数说明](./docs/config-reference.md)：所有配置字段、速度单位、换算公式、有效范围和方向标定。
- [USB 串口故障排查与解决](./docs/usb-serial-troubleshooting.md)：处理 CH341、`brltty`、`error -71`、权限和项目命令问题。

编辑 `config.toml`：

```toml
[serial]
port = "/dev/ttyUSB0"
baudrate = 115200
timeout_seconds = 0.5

[motion]
direction = "clockwise"
speed = 45.0
speed_unit = "degrees_per_second"
pulses_per_revolution = 288000
clockwise_is_protocol_forward = true
```

`direction` 可取：

- `clockwise`：顺时针。
- `counterclockwise`：逆时针。

`speed_unit` 可取：

| 配置值 | 含义 | 示例 |
| --- | --- | --- |
| `degrees_per_second` | 度/秒 | `45` 表示每秒 45 度 |
| `rpm` | 转/分 | `7.5` 表示每分钟 7.5 圈 |
| `seconds_per_revolution` | 秒/圈 | `8` 表示 8 秒一圈 |
| `radians_per_second` | 弧度/秒 | `0.7854` 约为每秒 45 度 |

### 标定每圈脉冲数

控制器接收的是脉冲频率，不直接接收角速度：

```text
每圈脉冲数 = 电机每圈整步数 × 驱动器细分 × 总减速比
脉冲频率 = 每秒转数 × 每圈脉冲数
```

当前转台实测 `1600` 脉冲旋转 `2°`，因此每度需要 `800` 脉冲，每圈需要 `288000` 脉冲。配置速度为 `45°/s` 时，程序发送 `36000` 脉冲/秒，理论上 8 秒转一圈。

CL-01A 接受 `400-40000` 脉冲/秒。按当前 `288000` 脉冲/圈标定，理论角速度范围为 `0.5-50°/s`；`45°/s` 已达到控制器频率上限的 90%。程序会在连接或启动前校验换算结果，超出范围时不会发送运动命令。

### 校准方向

以低速开始短时间测试：若选择“顺时针”但实物逆时针旋转，把 `clockwise_is_protocol_forward` 改为 `false`。不要同时修改驱动器接线和此配置，否则方向关系会再次反转。

## GUI 使用

```bash
uv run rotation-platform-gui --config config.toml
```

也可以从统一命令入口启动：

```bash
uv run rotation-platform --config config.toml gui
```

操作顺序：选择串口，确认方向、速度和每圈脉冲数，点击“连接”，再点击“开始旋转”。“停止”发送协议暂停命令；“保存配置”把当前界面参数写入指定配置文件。

更改运动参数后无需重新连接，下一次“开始旋转”会使用界面的最新值。更改串口需要先断开再连接。

## 命令行使用

先离线校验配置和速度换算：

```bash
uv run rotation-platform --config config.toml validate
```

列出串口：

```bash
uv run rotation-platform --config config.toml list-ports
```

按配置连续旋转，按 `Ctrl+C` 时程序发送停止命令：

```bash
uv run rotation-platform --config config.toml run
```

单独发送停止命令：

```bash
uv run rotation-platform --config config.toml stop
```

相对旋转 90 度；负数表示相反方向：

```bash
uv run rotation-platform --config config.toml move 90
uv run rotation-platform --config config.toml move -10
```

读取位置、速度、输入位和工作状态：

```bash
uv run rotation-platform --config config.toml status
```

## Python API

```python
from rotation_platform import CL01AController, RotationPlatform, load_config

config = load_config("config.toml")

with CL01AController(
    config.serial.port,
    baudrate=config.serial.baudrate,
    timeout=config.serial.timeout_seconds,
) as controller:
    platform = RotationPlatform(controller, config.motion)
    platform.move_degrees(5)  # 首次测试使用小角度
```

底层 `CL01AController` 还提供 `move_absolute`、`move_relative`、`home_program_zero`、`home_mechanical_zero` 和 `set_output`。机械回零仅可在零点输入已经正确接线并配置后使用。

## 测试和代码检查

```bash
uv run pytest
uv run ruff check .
```

测试只验证软件帧和换算逻辑，不表示已经完成实物验收。上线前至少验证：

1. 硬件急停和正/负限位有效。
2. `clockwise` 与转台实际方向一致。
3. `pulses_per_revolution` 经实测标定。
4. 通信中断或程序退出后，设备处于可接受的安全状态。
5. 长时间运行不丢步、不过热，线缆不会缠绕。

## Git 管理

常规环境中直接使用标准 Git 命令：

```bash
git status
git add .
git commit -m "描述本次修改"
```

本项目忽略虚拟环境、缓存、构建产物、本机 `config.toml` 和运行环境使用的 `.git-local`。应提交不含设备私有参数的 `config.example.toml`。

## 故障排查

完整诊断流程见 [USB 串口故障排查与解决](./docs/usb-serial-troubleshooting.md)。

| 现象 | 检查项 |
| --- | --- |
| 无法打开串口 | 设备路径、`dialout` 权限、是否被其他程序占用 |
| 发送成功但不转 | CL-01A 是否处于串口模式，波特率是否为 115200，驱动器是否使能 |
| 方向相反 | 调整 `clockwise_is_protocol_forward`，然后低速复测 |
| 速度或角度不准 | 重新标定每圈脉冲数，检查细分、减速比、丢步和打滑 |
| 状态读取超时 | 确认固件支持状态返回，检查 RS-232 线序和超时配置 |
| GUI 无法启动 | 安装系统 Tk 包，并确认当前 Python 能执行 `import tkinter` |

协议详情及硬件注意事项见 [CL-01指令集说明.txt](./CL-01指令集说明.txt)。
