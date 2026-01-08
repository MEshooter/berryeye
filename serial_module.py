import serial, threading, time

class SerialManager:
    def __init__(self, port="/dev/ttyAMA0", baudrate=115200, data_callback=None):
        self.port, self.baud, self.callback = port, baudrate, data_callback
        self.ser, self.running, self.thread = None, False, None

    def start(self):
        """Initialize serial port and start the background reading thread."""
        try:
            # timeout=1.0 allows the thread to wake up periodically to check self.running 
            # while keeping CPU usage at 0% during the wait.
            self.ser = serial.Serial(self.port, self.baud, timeout=1.0)
            self.running = True
            self.thread = threading.Thread(target=self._read_loop, daemon=True)
            self.thread.start()
            print(f"[*] Serial started (blocking mode): {self.port}")
        except Exception as e: print(f"[!] Serial open failed: {e}")

    def stop(self):
        """Stop the loop and release the serial port."""
        self.running = False
        if self.ser and self.ser.is_open: self.ser.close() 
        if self.thread: self.thread.join(timeout=1)

    def send(self, data_str):
        """Send a string to the serial port followed by a newline."""
        if self.ser and self.ser.is_open:
            try:
                self.ser.write(f"{data_str}\n".encode('utf-8'))
            except Exception as e: print(f"[!] Serial send error: {e}")

    def _read_loop(self):
        """Internal loop for blocking data retrieval."""
        while self.running:
            try:
                if self.ser.is_open:
                    # readline() blocks until a '\n' is received or timeout (1s) occurs
                    line = self.ser.readline().decode('utf-8', errors='ignore').strip()
                    if line:
                        print(f"[MCU -> RPi]: {line}")
                        if self.callback: self.callback(line)
            except (serial.SerialException, AttributeError): 
                break # Port closed or disconnected
            except Exception as e:
                print(f"[!] Serial read error: {e}")
                time.sleep(1) # Delay to prevent rapid error logging