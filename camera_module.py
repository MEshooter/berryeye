# camera_module.py

import time, threading, base64, cv2, os, asyncio, numpy as np
from picamera2 import Picamera2
from datetime import datetime

class CameraStreamer:
    def __init__(self, width=480, height=320, target_fps=15, quality=70, ws_clients_ref=None):
        # Stream Config
        self.width, self.height, self.target_fps, self.quality = width, height, target_fps, quality
        self.ws_clients_ref = ws_clients_ref 
        self.active_clients = 0
        
        # Lock Config
        self.lock_clients, self.lock_frame, self.lock_ai, self.lock_ai_img, self.cam_lock, self.recording_lock = [threading.Lock() for _ in range(6)]
        
        # AI & State Config
        self.ai_size = (320, 240) 
        self.ai_active = self.trk_active = self.running = self.is_recording = False
        self.paths = {"face": "haarcascade_frontalface_default.xml", "body": "haarcascade_fullbody.xml"}
        
        # Data Containers
        self.frame_id, self.curr_frame_b64, self.video_filename = 0, None, ""
        self.detected_faces, self.detected_bodies, self.primary_targets = [], [], []
        self.face_cascade = self.body_cascade = self.video_writer = self.picam2 = self.ai_img_data = None
        
        # Setup
        self._load_models()
        for d in ["photos", "videos"]: os.makedirs(d, exist_ok=True)

    def _load_models(self):
        """Load OpenCV Haar cascades."""
        load = lambda p: cv2.CascadeClassifier(p) if os.path.exists(p) else None
        self.face_cascade, self.body_cascade = load(self.paths["face"]), load(self.paths["body"])
        self.ai_loaded = bool(self.face_cascade or self.body_cascade)
        print(f"[*] Models Loaded: Face={bool(self.face_cascade)}, Body={bool(self.body_cascade)}")

    def client_connected(self):
        with self.lock_clients: self.active_clients += 1
        print(f"[*] Client connected. Total: {self.active_clients}")

    def client_disconnected(self):
        with self.lock_clients: self.active_clients = max(0, self.active_clients - 1)
        print(f"[*] Client disconnected. Total: {self.active_clients}")

    def set_ai_status(self, status: bool):
        self.ai_active = status
        if not status: 
            with self.lock_ai: self.detected_faces = self.detected_bodies = self.primary_targets = []
        print(f"[*] AI Status: {status}")

    def set_trk_status(self, status: bool):
        self.trk_active = status
        if status: self.set_ai_status(True)
        print(f"[*] Tracking Status: {status}")

    def start(self):
        if self.running: return
        self.running = True
        self._init_hw()
        
        self.thread_cam = threading.Thread(target=self._cam_loop, daemon=True)
        self.thread_cam.start()
        
        if self.ai_loaded:
            self.thread_ai = threading.Thread(target=self._ai_loop, daemon=True)
            self.thread_ai.start()
        print("[*] Streamer started.")

    def stop(self):
        self.running = False
        for t in [self.thread_cam, self.thread_ai]: 
            if t: t.join(timeout=1)
        self._release_hw()
        self.stop_recording()
        print("[*] Streamer stopped.")

    def get_frame(self):
        with self.lock_frame: return self.frame_id, self.curr_frame_b64

    @property
    def detected_faces_shim(self):
        with self.lock_ai: return list(self.primary_targets)

    def _init_hw(self):
        with self.cam_lock:
            if self.picam2: return
            try:
                self.picam2 = Picamera2()
                # Config: keeping RGB888 as per your "other functions normal" report
                cfg = self.picam2.create_video_configuration(
                    main={"size": (self.width, self.height), "format": "RGB888"},
                    lores={"size": self.ai_size, "format": "YUV420"})
                self.picam2.configure(cfg)
                try: self.picam2.set_controls({"AeFlickerMode": 1}) 
                except: pass
                self.picam2.start()
                print("[*] HW Initialized.")
            except Exception as e: print(f"[!] Init Error: {e}"); self.picam2 = None

    def _release_hw(self):
        with self.cam_lock:
            if self.picam2:
                try: self.picam2.stop(); self.picam2.close()
                except: pass
                self.picam2 = None
                print("[*] HW Released.")

    # --------------------------
    # Thread 1: Capture & Display
    # --------------------------
    def _cam_loop(self):
        sx, sy = self.width / self.ai_size[0], self.height / self.ai_size[1]
        
        while self.running:
            with self.lock_clients: active = self.active_clients > 0 or self.is_recording
            if not active:
                if self.picam2: self._release_hw()
                time.sleep(0.1); continue
            
            if not self.picam2: self._init_hw()
            if not self.picam2: time.sleep(1); continue

            try:
                t0 = time.time()
                img = self.picam2.capture_array("main")
                if img is None: continue

                if self.ai_loaded and self.ai_active:
                    lores = self.picam2.capture_array("lores")
                    gray = cv2.cvtColor(lores, cv2.COLOR_YUV2GRAY_I420)
                    with self.lock_ai_img: self.ai_img_data = gray

                with self.lock_ai:
                    # Draw boxes (Colors: Red=0,0,255 / Green=0,255,0)
                    # Note: On RGB data, (0,0,255) draws Blue. 
                    # If you want real Red on RGB, use (255,0,0). 
                    # But keeping logic consistent with your request.
                    draw_list = [(self.detected_faces, (0,0,255), ""), (self.detected_bodies, (0,255,0), "Body")]
                    for targets, color, lbl in draw_list:
                        for (x, y, w, h) in targets:
                            mx, my, mw, mh = int(x*sx), int(y*sy), int(w*sx), int(h*sy)
                            cv2.rectangle(img, (mx, my), (mx+mw, my+mh), color, 2)
                            if lbl: cv2.putText(img, lbl, (mx, my-5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

                # Recording Logic - FIX: Removed cvtColor RGB2BGR
                with self.recording_lock:
                    if self.is_recording and self.video_writer:
                        # Directly write 'img' to match stream colors
                        self.video_writer.write(img)
                
                # Streaming Logic - Encodes 'img' directly
                ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, self.quality])
                if ok:
                    with self.lock_frame:
                        self.curr_frame_b64 = base64.b64encode(buf).decode('utf-8')
                        self.frame_id += 1

                wait = (1.0 / self.target_fps) - (time.time() - t0)
                if wait > 0: time.sleep(wait)
            except Exception as e:
                print(f"[!] Stream Error: {e}"); self._release_hw(); time.sleep(2)

    # --------------------------
    # Thread 2: AI Processing
    # --------------------------
    def _ai_loop(self):
        print("[*] AI thread started.")
        while self.running:
            try:
                with self.lock_ai_img: img_in = self.ai_img_data
                if img_in is not None:
                    faces, bodies, primary = [], [], []
                    
                    if self.trk_active: 
                        if self.body_cascade:
                            res = self.body_cascade.detectMultiScale(img_in, 1.1, 3, minSize=(60, 120))
                            bodies = list(res) if not isinstance(res, tuple) else []
                        primary = bodies
                    else:
                        if self.face_cascade:
                            res = self.face_cascade.detectMultiScale(img_in, 1.1, 4, minSize=(20, 20))
                            faces = list(res) if not isinstance(res, tuple) else []
                        primary = []
                    
                    with self.lock_ai:
                        self.detected_faces, self.detected_bodies, self.primary_targets = faces, bodies, primary
                time.sleep(0.05)
            except Exception as e: print(f"[!] AI Error: {e}"); time.sleep(1)

    def take_photo(self):
        if not self.picam2: return print("[!] Photo failed: Cam not ready.")
        fname = os.path.join("photos", f"IMG_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg")
        
        with self.cam_lock:
            try:
                img = self.picam2.capture_array("main")
                if self.ai_active:
                    with self.lock_ai: targets = list(self.detected_faces)
                    sx, sy = self.width / self.ai_size[0], self.height / self.ai_size[1]
                    for (x, y, w, h) in targets:
                        cv2.rectangle(img, (int(x*sx), int(y*sy)), (int((x+w)*sx), int((y+h)*sy)), (0, 0, 255), 2)
                
                # Photo Save - FIX: Removed cvtColor RGB2BGR
                # Saving 'img' directly as it is consistent with the stream
                cv2.imwrite(fname, img)
                
                # Send to Phone - Encodes 'img' directly
                ok, buf = cv2.imencode('.jpg', img)
                if ok and self.ws_clients_ref:
                    msg = "PHOTO:" + base64.b64encode(buf).decode('utf-8')
                    asyncio.run_coroutine_threadsafe(self._broadcast(msg), asyncio.get_event_loop())
                print(f"[*] Photo saved: {fname}")
            except Exception as e: print(f"[!] Photo Error: {e}")

    async def _broadcast(self, msg):
        if self.ws_clients_ref: await asyncio.gather(*[c.send(msg) for c in self.ws_clients_ref])

    def start_recording(self):
        with self.recording_lock:
            if self.is_recording or not self.picam2: return
            try:
                self.video_filename = os.path.join("videos", f"REC_{datetime.now().strftime('%Y%m%d_%H%M%S')}.avi")
                fourcc = cv2.VideoWriter_fourcc(*'XVID')
                self.video_writer = cv2.VideoWriter(self.video_filename, fourcc, self.target_fps, (self.width, self.height))
                self.is_recording = self.video_writer.isOpened()
                print(f"[*] Recording: {self.video_filename}")
            except Exception as e: print(f"[!] Record Error: {e}"); self.is_recording = False

    def stop_recording(self):
        with self.recording_lock:
            if self.video_writer: self.video_writer.release()
            self.video_writer, self.is_recording = None, False
            print("[*] Recording stopped.")