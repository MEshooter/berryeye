# BerryEye

## 项目简介

`berryeye` 是四驱视觉小车系统中的树莓派侧模块，负责视觉感知、视频推流、云台舵机控制，以及与 mbed 主控板之间的串口通信。

它在整体系统中的职责包括：

- 控制摄像头采集图像
- 通过 WebSocket 向上位机或手机端推送视频流
- 根据串口命令执行拍照、录像、AI 开关、跟踪开关、云台转动
- 通过串口与 mbed 主控进行双向通信

## 模块定位

在整套系统中，`berryeye` 处于“树莓派上层控制节点”的位置：

- mbed 主控负责底盘运动和超声波避障
- `berryeye` 负责摄像头、视觉、云台和多媒体功能
- 手机端可直接通过 WebSocket 连接树莓派查看视频

## 目录结构

```text
berryeye/
├─ main.py                              主程序入口
├─ camera_module.py                     摄像头、检测、录像、拍照、推流
├─ serial_module.py                     串口读写封装
├─ haarcascade_frontalface_default.xml  人脸检测模型
└─ haarcascade_fullbody.xml             全身检测模型
```

## 硬件环境

本模块运行于树莓派平台，依赖如下硬件：

- Raspberry Pi
- 摄像头模块
- 两路舵机
- 与 mbed 主控连接的串口

当前代码中使用的硬件映射为：

- 串口：`/dev/serial0`
- 波特率：`115200`
- 左右舵机：`GPIO 12`
- 上下舵机：`GPIO 13`
- WebSocket 服务端口：`8765`

## 软件依赖

从源码看，本模块依赖以下 Python 库：

- `websockets`
- `gpiozero`
- `pigpio`
- `opencv-python`
- `numpy`
- `picamera2`
- `pyserial`

此外还依赖：

- Python 3
- Raspberry Pi OS 环境
- 已启用并可用的串口设备
- 已启用并可用的摄像头环境

## 核心功能

### 1. 串口命令接收与执行

`main.py` 启动 `SerialManager` 后，会持续接收来自 mbed 主控的串口文本命令。

当前支持的命令包括：

- `: SVO LR angle`
- `: SVO UD angle`
- `: AI 1/0`
- `: TRK 1/0`
- `: CAM SHOT`
- `: CAM REC`
- `: CAM END`

处理逻辑如下：

- `SVO`：控制云台舵机角度
- `AI`：开启或关闭 AI 检测
- `TRK`：开启或关闭跟踪模式
- `CAM SHOT`：拍照
- `CAM REC`：开始录像
- `CAM END`：停止录像

模块收到命令后还会通过串口返回确认信息，例如：

```text
RPi Got: : CAM SHOT
```

### 2. 视频流推送

模块通过 WebSocket 对外提供视频流服务：

- 地址格式：`ws://<树莓派IP>:8765`
- 推送内容为 JPEG 图像的 Base64 编码
- 上位机或手机端连接后即可实时查看摄像头画面

### 3. AI 检测

`camera_module.py` 中使用 OpenCV Haar Cascade 完成轻量级视觉检测。

当前包含两个模型：

- 人脸检测：`haarcascade_frontalface_default.xml`
- 全身检测：`haarcascade_fullbody.xml`

逻辑上：

- 普通 AI 模式主要使用人脸检测
- 跟踪模式优先使用人体检测

### 4. 拍照与录像

模块支持：

- 拍照保存到 `photos/`
- 录像保存到 `videos/`

文件名使用时间戳自动生成，例如：

- `IMG_YYYYMMDD_HHMMSS.jpg`
- `REC_YYYYMMDD_HHMMSS.avi`

### 5. 云台控制

模块通过 `gpiozero.AngularServo` 控制两个舵机：

- 左右方向：`servo_lr`
- 上下方向：`servo_ud`

当前舵机角度范围配置为：

- 最小角度：`-90`
- 最大角度：`90`

## 软件架构

### 主程序入口

`main.py` 负责：

- 初始化舵机
- 初始化摄像头模块
- 初始化串口管理器
- 启动 WebSocket 服务
- 启动摄像头线程和串口线程

### 摄像头模块

`camera_module.py` 是核心模块，内部维护了多个状态和线程：

- 相机采集线程
- AI 处理线程
- 录像状态
- 当前视频帧缓存
- 检测框结果缓存

主要接口包括：

- `start()`
- `stop()`
- `get_frame()`
- `set_ai_status()`
- `set_trk_status()`
- `take_photo()`
- `start_recording()`
- `stop_recording()`

### 串口模块

`serial_module.py` 封装了一个简单的后台串口读取器：

- 以阻塞式 `readline()` 读取文本
- 单独线程中运行
- 读到一整行后回调给上层处理
- 发送时自动追加换行

## 工作流程

### 启动流程

1. 启动 `main.py`
2. 初始化串口与舵机
3. 初始化摄像头模块
4. 启动后台线程
5. 启动 WebSocket 服务
6. 等待手机端或上位机接入

### 客户端接入后

1. 客户端通过 WebSocket 连接树莓派
2. 摄像头开始保持活动状态
3. 视频帧被持续推送给客户端
4. 如果 AI 打开，则在图像上叠加检测框

### 与主控协作

1. mbed 主控将 `SVO/CAM/AI/TRK` 等命令透传给树莓派
2. `berryeye` 解析后执行对应动作
3. `berryeye` 再向主控回送确认字符串

## 与主项目的接口关系

本模块与底盘主控项目 `Project` 直接关联。

在主控项目中，以下命令会透传到树莓派：

- `SVO`
- `CAM`
- `AI`
- `TRK`

因此本模块可以看作：

- 小车系统的视觉子系统
- 云台与摄像头执行端
- 视频服务端

## 当前实现特点

### 已实现

- 串口命令控制舵机
- 串口控制拍照与录像
- WebSocket 视频推流
- Haar Cascade 视觉检测
- AI 开关与跟踪开关
- 自动管理相机启停

### 值得注意的点

- 模型属于传统 Haar Cascade，适合轻量级场景，但检测能力有限
- WebSocket 推送的是 Base64 图像帧，而非标准视频编码流
- 当前代码中会向串口发送 `OBJ:cx,cy,...` 形式的数据，但下游是否完整接入需要结合主控项目确认

## 运行方式

可直接运行：

```bash
python3 main.py
```

启动后终端会输出：

- WebSocket 地址
- 串口配置
- 模型加载状态
- 客户端连接状态

## 调试建议

- 若串口无法通信，优先检查 `/dev/serial0` 和波特率配置
- 若摄像头无法启动，优先检查 `picamera2` 和系统摄像头配置
- 若检测功能无效，检查 Haar 模型文件是否存在
- 若手机端无法看视频，检查树莓派 IP 和 8765 端口连通性

