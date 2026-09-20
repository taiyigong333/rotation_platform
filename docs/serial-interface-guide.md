# 串口接口查找与验证

本文说明如何在 Linux 中找到连接 CL-01A 的串口设备，并把正确的设备路径写入 `config.toml`。这里的“接口”指 Linux 串口设备文件，例如 `/dev/ttyUSB0`，不是 Python 函数接口。

若遇到 `brltty` 抢占 CH341、`error -71`、串口权限不足或 `uv` 找不到命令，请直接参考 [USB 串口故障排查与解决](./usb-serial-troubleshooting.md)。

## 1. 确认物理连接

本项目使用以下链路：

```text
Linux 主机 -> USB-RS-232 适配器 -> CL-01A DB9 -> 步进驱动器 -> 旋转平台
```

连接前确认：

- 使用的是 **USB-RS-232** 适配器，不是 USB-TTL 模块。两者电平不同，错误连接可能导致无法通信或损坏设备。
- CL-01A 与步进驱动器已经按设备说明书接线并上电。
- DB9 线序以设备说明书和实际适配器定义为准，不要仅凭接口外形判断直连线或交叉线。
- CL-01A 已切换到串口控制模式，波特率设置为 `115200`。
- 硬件急停、正负限位和机械安装已经检查完毕。

## 2. 使用项目命令列出串口

接入 USB-RS-232 适配器后执行：

```bash
uv run rotation-platform list-ports
```

典型输出：

```text
/dev/ttyUSB0    USB-Serial Controller
```

常见设备名称：

| 设备路径 | 常见来源 |
| --- | --- |
| `/dev/ttyUSB0` | FTDI、CH340、CP210x 等 USB 转串口适配器 |
| `/dev/ttyACM0` | USB CDC ACM 串口设备 |
| `/dev/ttyS0` | 主板物理串口 |

如果没有发现串口，先检查 USB 连接、电源和适配器驱动，再查看第 7 节。

## 3. 用插拔法确认对应设备

如果主机连接了多个串口，最可靠的初步方法是对比插拔前后的设备列表。

拔下目标适配器后执行：

```bash
ls -l /dev/ttyUSB* /dev/ttyACM* 2>/dev/null
```

插入适配器后再次执行同一命令。新出现的设备通常就是目标接口。还可以实时观察内核日志：

```bash
sudo dmesg --follow
```

插入适配器时通常会看到类似信息：

```text
usb 3-2: FTDI USB Serial Device converter now attached to ttyUSB0
```

按 `Ctrl+C` 退出日志查看。

## 4. 优先使用稳定设备路径

`/dev/ttyUSB0` 的编号可能在重启、改变 USB 插口或接入其他串口后变化。生产环境优先查看：

```bash
ls -l /dev/serial/by-id/
```

示例：

```text
usb-FTDI_FT232R_USB_UART_A10ABC-if00-port0 -> ../../ttyUSB0
```

可以直接把完整的稳定路径写入配置：

```toml
[serial]
port = "/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A10ABC-if00-port0"
baudrate = 115200
timeout_seconds = 0.5
```

如果 `/dev/serial/by-id/` 不存在，说明当前没有提供可用序列号的串口设备，或者系统未创建对应规则。此时可以继续使用 `/dev/ttyUSB0`，但每次开机后应重新确认编号。

## 5. 查看适配器身份

已知候选设备是 `/dev/ttyUSB0` 时，可查看厂商、型号和序列号：

```bash
udevadm info --query=property --name=/dev/ttyUSB0
```

重点关注：

- `ID_VENDOR`、`ID_VENDOR_ID`：适配器厂商。
- `ID_MODEL`、`ID_MODEL_ID`：适配器型号。
- `ID_SERIAL_SHORT`：硬件序列号，可用于区分多个同型号适配器。
- `DEVLINKS`：系统为该设备创建的稳定链接。

当主机上有多个相同适配器时，应根据物理标签和 `ID_SERIAL_SHORT` 建立一一对应关系。

## 6. 检查串口权限与占用

查看设备权限：

```bash
ls -l /dev/ttyUSB0
id -nG
```

多数 Linux 发行版把串口分配给 `dialout` 组。如果当前用户不在该组：

```bash
sudo usermod -aG dialout "$USER"
```

执行后需要注销并重新登录。不要长期使用 `sudo` 启动 GUI，也不要用 `chmod 777` 绕过权限管理。

检查串口是否被其他程序占用：

```bash
fuser /dev/ttyUSB0
```

如果返回进程号，先确认该进程用途，再正常关闭占用程序。串口调试助手、另一个 GUI 实例或后台服务都可能独占同一接口。

## 7. 无法找到接口时的排查顺序

1. 执行 `lsusb`，确认系统能识别 USB-RS-232 适配器。
2. 执行 `sudo dmesg --follow`，重新插拔适配器并观察驱动加载信息。
3. 执行 `uv run rotation-platform list-ports`，检查 pyserial 能否枚举设备。
4. 检查 `/dev/ttyUSB*`、`/dev/ttyACM*` 和 `/dev/serial/by-id/`。
5. 检查用户是否属于 `dialout` 组。
6. 使用 `fuser` 检查设备是否被占用。
7. 确认使用 RS-232 而不是 TTL 电平，并核对 DB9 线序。
8. 确认 CL-01A 已进入串口模式并设置为 `115200` 波特率。

## 8. 写入配置并验证

先复制配置模板：

```bash
cp config.example.toml config.toml
```

将确认过的路径写入 `serial.port`，然后执行离线校验：

```bash
uv run rotation-platform --config config.toml validate
```

离线校验只检查配置和速度换算，不访问硬件。随后可先发送只读状态查询：

```bash
uv run rotation-platform --config config.toml status
```

如果固件支持状态返回，程序会显示位置、速度、输入位和工作状态。状态查询超时不一定代表接口路径错误，也可能是控制器模式、线序或固件响应能力问题。

最后才进行低速、小角度动作测试：

```bash
uv run rotation-platform --config config.toml move 1
```

执行前必须确认急停和限位可用，并有人在设备旁观察。该命令主要验证通信和脉冲标定；`move` 使用角度的正负号直接选择相对运动方向，不读取连续旋转的 `direction`。

校准连续旋转方向时，使用 GUI 的“开始旋转”和“停止”，或者执行 `run` 后立即按 `Ctrl+C`。若实际方向不符合预期，立即停止，按照 [配置参数说明](./config-reference.md) 调整 `clockwise_is_protocol_forward`。

## 9. GUI 中选择接口

启动 GUI：

```bash
uv run rotation-platform-gui --config config.toml
```

点击“刷新”后，下拉框会列出 pyserial 当前发现的接口。也可以在串口输入框中直接填写 `/dev/serial/by-id/...` 稳定路径。更改串口路径后，需要先断开再重新连接。
