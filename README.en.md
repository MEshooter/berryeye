[![中文](https://img.shields.io/badge/语言-中文-red)](./README.md)
[![English](https://img.shields.io/badge/Language-English-blue)](./README.en.md)

# 4WD Visual Car Based on Mbed and Raspberry Pi - Vision Module

## Project Overview

`berryeye` is the Raspberry Pi-side module of the 4WD visual car system. It is based on Raspberry Pi Zero 2 W and runs on Raspberry Pi OS built on Debian Trixie.

Its responsibilities in the overall system include:

- Capturing images from the camera
- Streaming video to a client or phone via WebSocket
- Executing photo capture, recording, AI toggle, tracking toggle, and gimbal rotation commands received over serial
- Communicating bidirectionally with the mbed main controller through serial

For complete information about the whole project, see the [project homepage](https://github.com/MEshooter/mbed_mecanum_car).

## Directory Structure

```text
berryeye/
├─ main.py                              Program entry
├─ camera_module.py                     Camera, detection, recording, photo capture, streaming
├─ serial_module.py                     Serial read/write wrapper
├─ haarcascade_frontalface_default.xml  Face detection model
└─ haarcascade_fullbody.xml             Full-body detection model
```

## Hardware Environment

This module runs on a Raspberry Pi platform and depends on the following hardware:

- Raspberry Pi Zero 2 W
- Camera module
- Two servos
- Serial connection to the mbed main controller

The current hardware mapping used in code is:

- Serial port: `/dev/serial0`
- Baud rate: `115200`
- Left-right servo: `GPIO 12`
- Up-down servo: `GPIO 13`
- WebSocket service port: `8765`

## Software Dependencies

From the source code, this module depends on the following Python packages:

- `websockets`
- `gpiozero`
- `pigpio`
- `opencv-python`
- `numpy`
- `picamera2`
- `pyserial`

Note that before running this project, you need to start `pigpio` with:

```bash
sudo pigpiod
```

so that `pigpio` works correctly.

## Core Features

### 1. Receiving and Executing Serial Commands

After `main.py` starts `SerialManager`, it continuously receives text commands from the mbed main controller.

The currently supported commands include:

- `: SVO LR/UD angle` to control gimbal servo angles
- `: AI 1/0` to enable or disable AI detection
- `: TRK 1/0` to enable or disable tracking mode
- `: CAM SHOT` to take a photo
- `: CAM REC` to start recording
- `: CAM END` to stop recording

After receiving a command, the module also returns an acknowledgement string over serial, for example:

```text
RPi Got: : CAM SHOT
```

### 2. Video Streaming

The module provides a video stream service via WebSocket:

- Address format: `ws://<raspberry-pi-ip>:8765`
- The transmitted content is JPEG image data encoded in Base64
- A client or mobile device can view the camera feed in real time after connecting

### 3. AI Detection

`camera_module.py` uses OpenCV Haar Cascade for lightweight vision detection.

The current models include:

- Face detection: `haarcascade_frontalface_default.xml`
- Full-body detection: `haarcascade_fullbody.xml`

At the logic level:

- Normal AI mode mainly uses face detection
- Tracking mode prioritizes human body detection

### 4. Photo Capture and Recording

The module supports:

- Saving photos to `photos/`
- Saving videos to `videos/`

Filenames are generated automatically with timestamps, for example:

- `IMG_YYYYMMDD_HHMMSS.jpg`
- `REC_YYYYMMDD_HHMMSS.avi`

### 5. Gimbal Control

The module uses `gpiozero.AngularServo` to control two servos:

- Left-right direction: `servo_lr`
- Up-down direction: `servo_ud`

The current servo angle range is configured as:

- Minimum angle: `-90`
- Maximum angle: `90`

## Software Architecture

### Program Entry

`main.py` is responsible for:

- Initializing the servos
- Initializing the camera module
- Initializing the serial manager
- Starting the WebSocket service
- Starting the camera thread and serial thread

### Camera Module

`camera_module.py` is the core module. Internally, it manages the following states and threads:

- Camera capture thread
- AI processing thread
- Recording state
- Current video frame cache
- Detection box result cache

The main interfaces include:

- `start()`
- `stop()`
- `get_frame()`
- `set_ai_status()`
- `set_trk_status()`
- `take_photo()`
- `start_recording()`
- `stop_recording()`

### Serial Module

`serial_module.py` wraps a simple background serial reader:

- Reads text using blocking `readline()`
- Runs in a dedicated thread
- Calls back to the upper layer after a full line is read
- Automatically appends a newline when sending

## Workflow

### Startup Flow

1. Start `main.py`
2. Initialize serial and servos
3. Initialize the camera module
4. Start background threads
5. Start the WebSocket service
6. Wait for a phone or client to connect

### After a Client Connects

1. The client connects to the Raspberry Pi via WebSocket
2. The camera stays active
3. Video frames are continuously pushed to the client
4. If AI is enabled, detection boxes are overlaid on the image

### Cooperation with the Main Controller

1. The mbed controller forwards commands such as `SVO/CAM/AI/TRK` to the Raspberry Pi
2. `berryeye` parses and executes the corresponding action
3. `berryeye` sends an acknowledgement string back to the controller

## Interface Relationship with the Main Project

This module is directly associated with the chassis control project `Project`.

In the main controller project, the following commands are forwarded to the Raspberry Pi:

- `SVO`
- `CAM`
- `AI`
- `TRK`

## Current Implementation Characteristics

- Servo control through serial commands
- Photo and video control through serial commands
- WebSocket video streaming
- Vision detection based on Haar Cascade
- AI toggle and tracking toggle
- Automatic camera start/stop management

Things worth noting:

- The models are traditional Haar Cascade models. They are suitable for lightweight scenarios, but the detection capability is limited.
- Because live streaming in WeChat Mini Programs requires enterprise qualifications, the WebSocket sends Base64 image frames instead of a standard encoded video stream.

## How to Run

After the environment is configured, you can run:

```bash
python3 main.py
```

After startup, the terminal prints:

- WebSocket address
- Serial configuration
- Model loading status
- Client connection status
