import asyncio, websockets, socket, json
from gpiozero import AngularServo
from gpiozero.pins.pigpio import PiGPIOFactory
from time import sleep
from camera_module import CameraStreamer
from serial_module import SerialManager

# --- Configuration ---
WS_PORT = 8765
SERIAL_PORT = '/dev/serial0'
BAUDRATE = 115200

# --- Hardware Initialization ---
# Initialize GPIO Factory
factory = PiGPIOFactory()

# Common servo configuration to avoid repetition
servo_cfg = {
    "pin_factory": factory, "initial_angle": 0, 
    "min_angle": -90, "max_angle": 90, 
    "min_pulse_width": 0.0005, "max_pulse_width": 0.0025
}

# Initialize Servos (Left-Right on GPIO 12, Up-Down on GPIO 13)
servo_lr = AngularServo(12, **servo_cfg)
servo_ud = AngularServo(13, **servo_cfg)

# Initialize Camera
camera = CameraStreamer()

# --- Serial Data Handler ---
def on_serial_received(data):
    """
    Callback triggered when serial data is received from MCU.
    Protocol format example: ': SVO LR 90' or ': AI 1'
    """
    print(f"Received: {data.strip()}")
    uart.send(f"RPi Got: {data.strip()}") # Acknowledge
    
    parts = data.split()
    if not parts: return

    cmd_id = parts[0]

    # Handle 'Heartbeat' or Sleep command
    if cmd_id == "#":
        sleep(1e-6)
        
    # Handle Action Commands
    elif cmd_id == ":":
        if len(parts) < 2: return
        cmd = parts[1]
        
        try:
            # Servo Control: : SVO [DIR] [ANGLE]
            if cmd == "SVO" and len(parts) >= 4:
                direction, angle = parts[2], int(parts[3])
                if direction == "LR": servo_lr.angle = angle
                elif direction == "UD": servo_ud.angle = angle
                
            # AI Toggle: : AI [1/0]
            elif cmd == "AI" and len(parts) >= 3:
                camera.set_ai_status(int(parts[2]) == 1)
                
            # Tracking Toggle: : TRK [1/0]
            elif cmd == "TRK" and len(parts) >= 3:
                camera.set_trk_status(int(parts[2]) == 1)
                
            # Camera Operations: : CAM [OP]
            elif cmd == "CAM" and len(parts) >= 3:
                op = parts[2]
                if op == "SHOT": camera.take_photo()
                elif op == "REC": camera.start_recording()
                elif op == "END": camera.stop_recording()
                
            else:
                print("Invalid Command Format")
        except ValueError:
            print("Data Type Error")
    else:
        print(f"[*] Unknown Data: {data}")

# Initialize Serial Manager
uart = SerialManager(port=SERIAL_PORT, baudrate=BAUDRATE, data_callback=on_serial_received)

# --- Utilities ---
def get_host_ip():
    """Get the local IP address of the Raspberry Pi."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('8.8.8.8', 80))
            return s.getsockname()[0]
    except:
        return "127.0.0.1"

# --- WebSocket Handler ---
async def ws_handler(ws):
    """Handles video streaming and AI coordinate feedback."""
    client_ip = ws.remote_address[0]
    print(f"[+] Client Connected: {client_ip}")
    
    # Notify camera module to wake up
    camera.client_connected()
    
    last_sent_id = -1
    
    try:
        while True:
            # 1. Video Streaming
            # Only send if frame data exists and ID has incremented
            current_id, frame_data = camera.get_frame()
            if frame_data and current_id > last_sent_id:
                await ws.send(frame_data)
                last_sent_id = current_id
            
            # 2. AI Tracking Feedback
            # If AI is active, calculate target center and send to Serial
            if camera.ai_active:
                targets = []
                # Use lock to safely access shared detection data
                with camera.lock_ai:
                    targets = list(camera.detected_faces)
                
                if targets:
                    x, y, w, h = targets[0]
                    cx, cy = int(x + w / 2), int(y + h / 2)
                    # Send coordinates: OBJ:CX,CY,HW,HH
                    uart.send(f"OBJ:{cx},{cy},{w/2},{h/2}")
            
            # Control loop rate (~25 FPS)
            await asyncio.sleep(0.04)
            
    except websockets.ConnectionClosed:
        print("[-] Client Disconnected")
    except Exception as e:
        print(f"[!] WS Error: {e}")
    finally:
        # Notify camera module to sleep/cleanup
        camera.client_disconnected()

# --- Main Entry Point ---
async def main():
    # Start background threads
    camera.start()
    uart.start()
    uart.send("RPi System Started.\n")
    
    ip = get_host_ip()
    print("=" * 40)
    print(f"[*] WebSocket Server: ws://{ip}:{WS_PORT}")
    print(f"[*] Serial Port: {SERIAL_PORT} @ {BAUDRATE}")
    print("=" * 40)
    
    # Start WebSocket Server
    async with websockets.serve(ws_handler, "0.0.0.0", WS_PORT):
        await asyncio.Future() # Run forever

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopping System...")
        camera.stop()
        uart.stop()