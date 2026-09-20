# 配置参数说明

本项目使用 TOML 配置文件。默认命令读取当前目录下的 `config.toml`，也可以通过 `--config` 指定其他文件。

## 1. 创建与校验配置

从模板创建本机配置：

```bash
cp config.example.toml config.toml
```

校验配置：

```bash
uv run rotation-platform --config config.toml validate
```

校验成功时会显示换算后的控制器脉冲频率，例如：

```text
配置有效；控制器速度: 36000 脉冲/秒
```

`config.toml` 已加入 `.gitignore`，适合保存本机设备路径和标定值；`config.example.toml` 是可提交的公共模板。配置解析器会拒绝拼错或未知的字段，避免参数未生效却不报错。

## 2. 完整示例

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

所有字段都有程序默认值，但实际使用时建议显式填写，尤其是 `port` 和 `pulses_per_revolution`。

## 3. `[serial]` 串口参数

### `port`

| 属性 | 值 |
| --- | --- |
| 类型 | 字符串 |
| 默认值 | `"/dev/ttyUSB0"` |
| 限制 | 不能为空 |

Linux 串口设备路径。接口查找方法见 [串口接口查找与验证](./serial-interface-guide.md)。

开发测试可使用 `/dev/ttyUSB0`。长期部署优先使用不随枚举顺序变化的路径：

```toml
port = "/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A10ABC-if00-port0"
```

### `baudrate`

| 属性 | 值 |
| --- | --- |
| 类型 | 整数 |
| 默认值 | `115200` |
| 有效值 | 只能是 `115200` |

CL-01A 项目协议固定使用 `115200` 波特率。数据格式为 8 数据位、无校验、1 停止位、无流控，即 `115200/8N1`。这些固定格式由程序设置，不需要额外配置。

### `timeout_seconds`

| 属性 | 值 |
| --- | --- |
| 类型 | 浮点数或整数，单位为秒 |
| 默认值 | `0.5` |
| 有效范围 | 大于 `0` |

串口读写超时时间。它主要影响状态查询和串口异常时的等待时间，不改变运动持续时间。

- 本机直连通常从 `0.5` 秒开始。
- 通信链路较慢或偶发超时时，可以尝试 `1.0` 秒。
- 值过小可能使正常回复被误判为超时。
- 值过大会让断线或无响应时的界面等待变长。

## 4. `[motion]` 运动参数

### `direction`

| 属性 | 值 |
| --- | --- |
| 类型 | 字符串枚举 |
| 默认值 | `"clockwise"` |
| 有效值 | `"clockwise"`、`"counterclockwise"` |

表示用户期望的物理旋转方向：

- `clockwise`：顺时针。
- `counterclockwise`：逆时针。

观察方向必须在现场统一，例如约定“从转台上方向下看”。否则不同观察面看到的顺逆时针正好相反。

该字段用于 `run` 连续旋转和 GUI 的“开始旋转”。`move <角度>` 是相对定位命令，使用角度的正负号直接决定协议相对位移方向，不读取该字段。

### `speed`

| 属性 | 值 |
| --- | --- |
| 类型 | 正数 |
| 默认值 | `45.0` |
| 单位 | 由 `speed_unit` 决定 |

期望旋转速度。`speed` 本身只要求大于 `0`，但它与 `speed_unit`、`pulses_per_revolution` 换算出的脉冲频率必须处于 `400–40000` 脉冲/秒。

### `speed_unit`

| 配置值 | 含义 | 脉冲频率公式 |
| --- | --- | --- |
| `degrees_per_second` | 度/秒 | $f = vP/360$ |
| `rpm` | 转/分 | $f = vP/60$ |
| `seconds_per_revolution` | 秒/圈 | $f = P/v$ |
| `radians_per_second` | 弧度/秒 | $f = vP/(2\pi)$ |

其中：

- $f$ 是发送给控制器的脉冲频率，单位为脉冲/秒。
- $v$ 是 `speed`。
- $P$ 是 `pulses_per_revolution`。

程序将结果四舍五入到整数脉冲/秒，然后检查是否位于 `400–40000` 范围内。

以下配置在当前每圈 `288000` 脉冲的转台上都等于 `36000` 脉冲/秒，也就是每 8 秒转一圈：

```toml
# 四组选项任选一组，不要同时填写多个 speed 或 speed_unit
speed = 45.0
speed_unit = "degrees_per_second"

# speed = 7.5
# speed_unit = "rpm"

# speed = 8.0
# speed_unit = "seconds_per_revolution"

# speed = 0.785398
# speed_unit = "radians_per_second"
```

当 $P=288000$ 时，各单位对应的理论有效范围如下。边界附近可能受整数取整影响，应以 `validate` 结果为准。

| 单位 | 最低速度（400 脉冲/秒） | 最高速度（40000 脉冲/秒） |
| --- | ---: | ---: |
| 度/秒 | $0.5$ | $50$ |
| 转/分 | 约 $0.0833$ | 约 $8.3333$ |
| 秒/圈 | $720$ | $7.2$ |
| 弧度/秒 | 约 $0.00873$ | 约 $0.87266$ |

对于“秒/圈”，数值越小表示转速越快，因此表中最低脉冲频率对应更大的秒数。

### `pulses_per_revolution`

| 属性 | 值 |
| --- | --- |
| 类型 | 正整数 |
| 默认值 | `288000` |
| 单位 | 脉冲/圈 |

转台物理旋转一整圈所需的控制脉冲数。理论值为：

$$
P = N_{motor} \times M_{microstep} \times R_{total}
$$

其中：

- $N_{motor}$：电机每圈整步数，例如 1.8° 步进电机通常是 200 整步/圈。
- $M_{microstep}$：驱动器细分数。
- $R_{total}$：电机到转台的总减速比。

例如 200 整步/圈、16 细分、转台与电机 1:1，则理论值为 $200 \times 16 \times 1 = 3200$ 脉冲/圈。

当前转台采用实测标定：`1600` 脉冲旋转 `2°`，因此：

$$
P = \frac{1600}{2} \times 360 = 288000\ \text{脉冲/圈}
$$

最终应以实测标定值为准，因为实际系统还可能包含齿轮、同步带、蜗轮或其他传动结构。该值错误会同时导致：

- `move` 的实际角度不准确。
- 度/秒、RPM、秒/圈和弧度/秒的实际速度不准确。

### `clockwise_is_protocol_forward`

| 属性 | 值 |
| --- | --- |
| 类型 | 布尔值 |
| 默认值 | `true` |
| 有效值 | `true`、`false`，必须小写 |

定义 CL-01A 协议“正向”与转台物理顺时针方向之间的对应关系。电机接线、驱动器方向设置和观察方向都可能改变这个关系。

该字段与 `direction` 共同决定连续旋转命令的协议方向，不改变 `move <角度>` 的正负号语义。

| `direction` | `clockwise_is_protocol_forward` | 协议方向 |
| --- | --- | --- |
| `clockwise` | `true` | 正向 `0x09` |
| `counterclockwise` | `true` | 反向 `0x0A` |
| `clockwise` | `false` | 反向 `0x0A` |
| `counterclockwise` | `false` | 正向 `0x09` |

首次接线后按以下方式校准：

1. 统一观察转台的方向，例如从上向下观察。
2. 设为 `direction = "clockwise"` 和 `clockwise_is_protocol_forward = true`。
3. 确认急停、限位和运动空间安全。
4. 以最低允许速度执行很小角度运动。
5. 如果实际为逆时针，把 `clockwise_is_protocol_forward` 改为 `false`。
6. 再次执行小角度动作确认。

不要同时反接驱动器方向和修改此参数，否则方向会发生两次反转。

## 5. 配置使用方式

CLI 每次启动时读取指定配置：

```bash
uv run rotation-platform --config config.toml run
uv run rotation-platform --config config.toml move 10
uv run rotation-platform --config config.toml status
```

GUI 启动时读取配置：

```bash
uv run rotation-platform-gui --config config.toml
```

GUI 中修改方向、速度、单位或每圈脉冲数后，下一次点击“开始旋转”会使用新值。点击“保存配置”才会把界面值写回文件。修改串口路径后需要断开并重新连接。

## 6. 常见配置错误

### 换算结果低于 400 脉冲/秒

```text
换算结果为 89 脉冲/秒，超出控制器范围 400-40000 脉冲/秒
```

原因是当前速度、单位和每圈脉冲数组合过低。提高速度或核对 `pulses_per_revolution`，不要为了通过校验而填写虚假的脉冲数。

### 波特率无效

```text
CL-01A 的 serial.baudrate 必须为 115200
```

把 `baudrate` 恢复为 `115200`，并在控制器面板中确认相同设置。

### 未知配置项

```text
[motion] 包含未知配置项: speed_units
```

字段名拼写错误。应使用 `speed_unit`，程序不会静默忽略未知字段。

### TOML 字符串或布尔值格式错误

TOML 字符串需要双引号，布尔值使用小写 `true` 或 `false`：

```toml
direction = "clockwise"
clockwise_is_protocol_forward = true
```
