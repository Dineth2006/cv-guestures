import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import pyautogui
import numpy as np
import threading
import tkinter as tk
from tkinter import ttk
import time

# Configure PyAutoGUI for fast, non-blocking execution
pyautogui.PAUSE = 0
pyautogui.MINIMUM_SLEEP = 0
pyautogui.FAILSAFE = False

class GestureControlApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Gesture Control System")
        self.root.geometry("350x350")
        self.root.resizable(False, False)
        
        # State variables
        self.is_running = False
        self.show_preview = tk.BooleanVar(value=False)
        self.camera_index = tk.IntVar(value=0)
        self.smoothness_var = tk.DoubleVar(value=0.2) # Lower = smoother (more lag)
        self.tracking_thread = None
        
        # UI Elements
        self.status_label = ttk.Label(self.root, text="Status: Stopped", font=("Helvetica", 14, "bold"), foreground="red")
        self.status_label.pack(pady=20)
        
        self.toggle_btn = ttk.Button(self.root, text="Start Gesture Control", command=self.toggle_tracking)
        self.toggle_btn.pack(pady=10)
        
        # Camera selection dropdown
        cam_frame = ttk.Frame(self.root)
        cam_frame.pack(pady=5)
        ttk.Label(cam_frame, text="Camera Input:").pack(side=tk.LEFT)
        self.cam_combo = ttk.Combobox(cam_frame, values=["Camera 0", "Camera 1", "Camera 2", "Camera 3"], state="readonly", width=10)
        self.cam_combo.current(0)
        self.cam_combo.pack(side=tk.LEFT, padx=5)
        self.cam_combo.bind("<<ComboboxSelected>>", self.on_camera_change)
        
        # Smoothing Slider
        slider_frame = ttk.Frame(self.root)
        slider_frame.pack(pady=5)
        ttk.Label(slider_frame, text="Cursor Smoothing:").pack(side=tk.LEFT)
        self.smooth_slider = ttk.Scale(slider_frame, from_=0.01, to=1.0, variable=self.smoothness_var, orient=tk.HORIZONTAL, length=150)
        self.smooth_slider.pack(side=tk.LEFT, padx=5)
        
        self.preview_chk = ttk.Checkbutton(self.root, text="Show Camera Preview (Debug)", variable=self.show_preview)
        self.preview_chk.pack(pady=5)
        
        instructions = ttk.Label(self.root, text="To add more gestures, edit the\n'process_gestures' function in main.py.", justify=tk.CENTER)
        instructions.pack(pady=10)

        # Ensure we cleanup when closing the window
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def on_camera_change(self, event):
        val = self.cam_combo.get()
        idx = int(val.split(" ")[1])
        self.camera_index.set(idx)
        if self.is_running:
            # If changed while running, restart to apply
            self.stop_tracking()
            self.start_tracking()

    def toggle_tracking(self):
        if self.is_running:
            self.stop_tracking()
        else:
            self.start_tracking()

    def start_tracking(self):
        self.is_running = True
        self.status_label.config(text="Status: Running", foreground="green")
        self.toggle_btn.config(text="Stop Gesture Control")
        
        # Start the background thread
        self.tracking_thread = threading.Thread(target=self.tracking_loop, daemon=True)
        self.tracking_thread.start()

    def stop_tracking(self):
        self.is_running = False
        self.status_label.config(text="Status: Stopped", foreground="red")
        self.toggle_btn.config(text="Start Gesture Control")
        cv2.destroyAllWindows()

    def on_closing(self):
        self.is_running = False
        self.root.destroy()

    # --- Utility Functions ---
    def get_distance(self, point1, point2):
        return np.sqrt((point1.x - point2.x)**2 + (point1.y - point2.y)**2)

    def map_to_screen(self, val, min_val, max_val, screen_max):
        val = max(min_val, min(max_val, val))
        norm_val = (val - min_val) / (max_val - min_val)
        return int(norm_val * screen_max)

    # --- Core Processing Loop ---
    def tracking_loop(self):
        try:
            # Setup MediaPipe Tasks API
            base_options = python.BaseOptions(model_asset_path='hand_landmarker.task')
            options = vision.HandLandmarkerOptions(
                base_options=base_options,
                running_mode=vision.RunningMode.VIDEO,
                num_hands=1,
                min_hand_detection_confidence=0.7,
                min_hand_presence_confidence=0.7,
                min_tracking_confidence=0.7
            )
            landmarker = vision.HandLandmarker.create_from_options(options)

            screen_width, screen_height = pyautogui.size()
            
            # Try default backend first
            cam_idx = self.camera_index.get()
            cap = cv2.VideoCapture(cam_idx)
            if not cap.isOpened():
                # Fallback to DirectShow on Windows if default fails
                print(f"Default camera backend failed for index {cam_idx}, trying DirectShow...")
                cap = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW)
                
            if not cap.isOpened():
                print(f"Error: Cannot open camera {cam_idx}.")
                self.root.after(0, lambda: self.status_label.config(text="Status: Camera Error", foreground="red"))
                self.root.after(0, self.stop_tracking)
                return

            # Gesture state variables
            prev_y = None
            is_clicking_left = False
            is_clicking_right = False
            curr_mouse_x, curr_mouse_y = pyautogui.position()
            last_timestamp_ms = -1

            while self.is_running:
                success, frame = cap.read()
                if not success:
                    print("Warning: Failed to read from camera. Retrying...")
                    cv2.waitKey(100)
                    continue

                frame = cv2.flip(frame, 1)
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                
                # Convert to MediaPipe Image format
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
                
                # Ensure strictly increasing timestamp for VIDEO mode
                timestamp_ms = int(time.time() * 1000)
                if timestamp_ms <= last_timestamp_ms:
                    timestamp_ms = last_timestamp_ms + 1
                last_timestamp_ms = timestamp_ms
                
                # Detect hands
                results = landmarker.detect_for_video(mp_image, timestamp_ms)

                if results.hand_landmarks:
                    for hand_landmarks in results.hand_landmarks:
                        if self.show_preview.get():
                            # Draw simple dots for the preview
                            for landmark in hand_landmarks:
                                x = int(landmark.x * frame.shape[1])
                                y = int(landmark.y * frame.shape[0])
                                cv2.circle(frame, (x, y), 5, (0, 255, 0), -1)
                        
                        # ---------------------------------------------------------
                        # GESTURE PROCESSING
                        # ---------------------------------------------------------
                        state = {
                            "prev_y": prev_y,
                            "is_clicking_left": is_clicking_left,
                            "is_clicking_right": is_clicking_right,
                            "curr_mouse_x": curr_mouse_x,
                            "curr_mouse_y": curr_mouse_y,
                            "smooth_factor": self.smoothness_var.get(),
                            "screen_width": screen_width,
                            "screen_height": screen_height
                        }
                        
                        try:
                            new_state = self.process_gestures(hand_landmarks, state)
                            
                            # Update states
                            prev_y = new_state["prev_y"]
                            is_clicking_left = new_state["is_clicking_left"]
                            is_clicking_right = new_state["is_clicking_right"]
                            curr_mouse_x = new_state["curr_mouse_x"]
                            curr_mouse_y = new_state["curr_mouse_y"]
                        except Exception as e:
                            print(f"Error processing gestures: {e}")

                if self.show_preview.get():
                    cv2.imshow('Gesture Control Preview', frame)
                    cv2.waitKey(1)
                else:
                    try:
                        if cv2.getWindowProperty('Gesture Control Preview', cv2.WND_PROP_VISIBLE) >= 0:
                            cv2.destroyWindow('Gesture Control Preview')
                    except:
                        pass

            cap.release()
            cv2.destroyAllWindows()
            landmarker.close()
            
        except Exception as e:
            print(f"Fatal error in tracking loop: {e}")
            import traceback
            traceback.print_exc()
            self.root.after(0, lambda: self.status_label.config(text="Status: Fatal Error", foreground="red"))
            self.root.after(0, self.stop_tracking)

    # --- Gesture Logic Function (Easy to extend) ---
    def process_gestures(self, hand_landmarks, state):
        """
        Using MediaPipe Tasks API Landmark Indices:
        0: WRIST
        4: THUMB_TIP
        5: INDEX_FINGER_MCP
        8: INDEX_FINGER_TIP
        9: MIDDLE_FINGER_MCP
        12: MIDDLE_FINGER_TIP
        """
        wrist = hand_landmarks[0]
        thumb_tip = hand_landmarks[4]
        index_mcp = hand_landmarks[5]
        index_tip = hand_landmarks[8]
        middle_mcp = hand_landmarks[9]
        middle_tip = hand_landmarks[12]

        # Determine if fingers are pointing up
        index_up = index_tip.y < index_mcp.y
        middle_up = middle_tip.y < middle_mcp.y

        # Calculate distances for pinches
        pinch_left_dist = self.get_distance(thumb_tip, index_tip)
        pinch_right_dist = self.get_distance(thumb_tip, middle_tip)

        # -------------------------------------------------
        # GESTURE 1: Cursor Movement (Point Index Finger)
        # -------------------------------------------------
        target_x = self.map_to_screen(index_tip.x, 0.2, 0.8, state["screen_width"])
        target_y = self.map_to_screen(index_tip.y, 0.2, 0.8, state["screen_height"])
        
        state["curr_mouse_x"] += (target_x - state["curr_mouse_x"]) * state["smooth_factor"]
        state["curr_mouse_y"] += (target_y - state["curr_mouse_y"]) * state["smooth_factor"]
        
        pyautogui.moveTo(int(state["curr_mouse_x"]), int(state["curr_mouse_y"]))

        # -------------------------------------------------
        # GESTURE 2: Left Click (Pinch Thumb & Index)
        # -------------------------------------------------
        if pinch_left_dist < 0.05:
            if not state["is_clicking_left"]:
                pyautogui.click(button='left')
                state["is_clicking_left"] = True
        else:
            state["is_clicking_left"] = False

        # -------------------------------------------------
        # GESTURE 3: Right Click (Pinch Thumb & Middle)
        # -------------------------------------------------
        if pinch_right_dist < 0.05:
            if not state["is_clicking_right"]:
                pyautogui.click(button='right')
                state["is_clicking_right"] = True
        else:
            state["is_clicking_right"] = False

        # -------------------------------------------------
        # GESTURE 4: Scroll (Open Hand Moving Up/Down)
        # -------------------------------------------------
        # Condition: Index & Middle up, not pinching
        if index_up and middle_up and pinch_left_dist > 0.08 and pinch_right_dist > 0.08:
            if state["prev_y"] is not None:
                delta_y = wrist.y - state["prev_y"]
                if abs(delta_y) > 0.01:
                    scroll_amount = -int(delta_y * 3000) 
                    pyautogui.scroll(scroll_amount)
            state["prev_y"] = wrist.y
        else:
            state["prev_y"] = None

        return state

if __name__ == "__main__":
    root = tk.Tk()
    app = GestureControlApp(root)
    root.mainloop()
