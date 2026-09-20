# USB 串口故障排查与解决

本文记录 CL-01A 接入过程中实际遇到的 Linux USB 串口问题及解决办法，适用于 CH340/CH341 USB-RS232 适配器。其他芯片的设备路径和驱动名称可能不同，但排查思路相同。

## 1. 快速判断错误类型

| 错误或现象 | 主要原因 | 优先处理 |
| --- | --- | --- |
| `No such file or directory: '/dev/ttyUSB0'` | 串口设备节点不存在 | 检查 USB 枚举、驱动、`brltty` 和物理连接 |
| `Permission denied: '/dev/ttyUSB0'` | 当前进程不在设备所属组 | 加入并激活 `dialout` 组 |
| `Failed to spawn: rotation-platform` | 不在项目目录，`uv` 找不到项目命令 | 进入项目目录后执行 |
| `/dev/ttyUSB0` 出现后立即消失 | `brltty` 抢占 CH341，或 USB 连接不稳定 | 检查内核日志并处理 `brltty`/USB Hub |
| `Device or resource busy` | 串口被其他程序独占 | 使用 `fuser` 找到占用进程 |

先进入项目目录，避免把工作目录错误误判成串口故障：

```bash
cd ~/gcj/project/fast_vla/rotation_platform
```

## 2. 错误：找不到 `/dev/ttyUSB0`

典型错误：

```text
could not open port /dev/ttyUSB0: No such file or directory
```

这表示操作系统当前没有 `/dev/ttyUSB0`，程序尚未连接控制器，也没有发送运动命令。

### 2.1 检查系统是否创建串口

```bash
ls -l /dev/ttyUSB* /dev/ttyACM* 2>/dev/null
uv run rotation-platform list-ports
```

若两个命令都未发现串口，继续查看 USB 设备和内核日志：

```bash
lsusb
journalctl -k -n 100 --no-pager | grep -Ei 'usb|ttyUSB|ch341|brltty|error -71|EMI'
```

CH341 适配器常见的 USB ID 是 `1a86:7523`。系统正常绑定时，日志应包含：

```text
ch341-uart converter now attached to ttyUSB0
```

### 2.2 `brltty` 抢占 CH341

本机实际出现过以下日志：

```text
usbfs: interface 0 claimed by ch341 while 'brltty' sets config #1
ch341-uart converter now disconnected from ttyUSB0
```

原因是盲文设备服务 `brltty` 把 `1a86:7523` 误识别为其支持设备，在 CH341 驱动创建 `/dev/ttyUSB0` 后重新配置 USB 接口，导致串口立即消失。

先确认安装状态：

```bash
dpkg-query -W -f='${Status}\n' brltty
```

只有输出包含 `install ok installed` 才表示软件包仍处于安装状态；`deinstall ok config-files` 表示程序已卸载，仅保留配置文件。

如果这台主机不使用盲文设备，可以卸载：

```bash
sudo apt remove brltty
```

> 如果主机需要盲文辅助设备，不要卸载 `brltty`。应由系统管理员为 USB ID `1a86:7523` 配置精确的 udev 排除规则，避免影响无障碍设备。

卸载后必须让 USB 设备重新枚举：

1. 拔下 USB-RS232 适配器。
2. 等待数秒。
3. 将适配器直接插入主机 USB 接口。
4. 再次检查 `/dev/ttyUSB0`。

```bash
ls -l /dev/ttyUSB0
```

如果不方便重新插拔，可尝试重新加载驱动：

```bash
sudo modprobe -r ch341
sudo modprobe ch341
```

重新插拔通常比重新加载驱动更可靠，因为它会完整复位 USB 设备状态。

### 2.3 USB Hub、线缆或干扰问题

本机还出现过：

```text
disabled by hub (EMI?), re-enabling...
device not accepting address, error -71
```

`error -71` 通常表示 USB 协议通信失败。按以下顺序处理：

1. 不经过扩展 Hub，把适配器直接插入主机 USB 接口。
2. 更换主机 USB 接口，优先尝试机箱后部主板直连接口。
3. 更换 USB-RS232 适配器或 USB 线缆。
4. 让串口线远离电机电源线、驱动器输出线和其他强干扰源。
5. 检查设备供电和接地。

如果 `/dev/ttyUSB0` 反复出现和消失，应先解决物理连接稳定性，不要继续发送运动命令。

## 3. 错误：串口权限不足

典型错误：

```text
could not open port /dev/ttyUSB0: Permission denied
```

先查看设备权限：

```bash
ls -l /dev/ttyUSB0
```

典型输出：

```text
crw-rw---- 1 root dialout ... /dev/ttyUSB0
```

这表示只有 `root` 和 `dialout` 组成员可以访问设备。

### 3.1 加入 `dialout` 组

```bash
sudo usermod -aG dialout "$USER"
```

确认用户已经写入组数据库：

```bash
getent group dialout
```

输出中应包含当前用户名。

### 3.2 激活新的组权限

`usermod` 不会修改已经运行的终端进程。必须完整注销桌面会话并重新登录，然后检查：

```bash
id -nG
```

输出必须包含 `dialout`。

临时在当前终端激活组权限可以执行：

```bash
newgrp dialout
id -nG
```

也可以只让一条命令使用该组：

```bash
sg dialout -c 'uv run rotation-platform --config config.toml move 1'
```

长期使用应采用注销并重新登录的方式。不要使用以下做法：

- 不要用 `sudo uv run ...` 启动控制程序。
- 不要对串口执行 `chmod 777` 或长期设置为全局可写。
- 不要把程序长期以 `root` 身份运行。

这些做法会掩盖权限配置错误并扩大设备访问权限。

## 4. 错误：`uv` 找不到项目命令

典型错误：

```text
error: Failed to spawn: `rotation-platform`
cause: No such file or directory
```

如果命令是在 `~/gcj` 等上级目录执行，`uv` 找不到本项目的 `pyproject.toml` 和命令入口。进入项目目录：

```bash
cd ~/gcj/project/fast_vla/rotation_platform
uv run rotation-platform list-ports
```

如果项目环境尚未创建，先执行：

```bash
uv sync
```

该错误与 `/dev/ttyUSB0` 是否存在无关，应先修正工作目录，再判断串口状态。

## 5. 错误：串口被其他程序占用

检查占用进程：

```bash
fuser /dev/ttyUSB0
```

如果命令返回进程号，查看进程信息：

```bash
ps -fp <进程号>
```

确认用途后正常关闭对应程序。常见占用者包括：

- 另一个旋转平台 GUI 或 CLI 实例。
- 串口调试助手。
- ModemManager 或其他自动探测服务。
- 遗留的 Python 控制进程。

不要在不确认进程用途的情况下直接强制结束系统服务。

## 6. 修复后的验证顺序

### 第一步：确认设备稳定存在

```bash
ls -l /dev/ttyUSB0
sleep 3
ls -l /dev/ttyUSB0
```

两次都应看到同一设备。

### 第二步：确认当前会话权限

```bash
id -nG
```

输出应包含 `dialout`。

### 第三步：确认项目能枚举串口

```bash
uv run rotation-platform list-ports
```

应看到 `/dev/ttyUSB0`。

### 第四步：检查配置但不访问硬件

```bash
uv run rotation-platform --config config.toml validate
```

示例配置应输出：

```text
配置有效；控制器速度: 36000 脉冲/秒
```

### 第五步：进行最小运动测试

确认硬件急停、限位和运动空间安全后，只测试很小角度：

```bash
uv run rotation-platform --config config.toml move 1
```

确认通信、方向和标定正确后，再逐步增加角度。首次恢复通信时不要直接执行 `move 90` 或连续高速运行。

## 7. 一次性排查清单

按顺序执行并检查结果：

```bash
cd ~/gcj/project/fast_vla/rotation_platform

lsusb
ls -l /dev/ttyUSB* 2>/dev/null
uv run rotation-platform list-ports

getent group dialout
id -nG

fuser /dev/ttyUSB0

uv run rotation-platform --config config.toml validate
```

判断规则：

1. `lsusb` 没有适配器：检查 USB 接口、线缆或适配器硬件。
2. `lsusb` 有适配器但没有 `/dev/ttyUSB0`：检查内核日志、驱动、`brltty` 和 `error -71`。
3. 有 `/dev/ttyUSB0` 但 `id -nG` 没有 `dialout`：重新登录或使用 `newgrp dialout`。
4. 权限正常但端口被占用：关闭占用进程。
5. 串口可打开但控制器无响应：检查 RS-232 电平、DB9 线序、控制器串口模式和 `115200/8N1` 设置。

接口识别方法见 [串口接口查找与验证](./serial-interface-guide.md)，配置字段见 [配置参数说明](./config-reference.md)。
