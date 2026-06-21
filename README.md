# Gesture Control System

A standalone desktop application that uses your webcam to track hand gestures and maps them to system-wide computer actions (like moving the cursor, clicking, and scrolling). 

Powered by **Python**, **OpenCV**, and the **MediaPipe Tasks API** for high-performance ML hand tracking. 

## Features
* **Standalone GUI:** A clean Tkinter interface to start/stop the gesture tracking without an intrusive terminal or camera window.
* **Camera Selection:** Switch between multiple camera inputs (useful if you use virtual cameras or phone cameras like GlideX/Camo).
* **Debug Preview:** Easily toggle a visual preview to see what the camera sees and ensure gestures are being recognized.
* **Background Execution:** Runs seamlessly in the background and controls your system using PyAutoGUI.

### Default Gestures
1. **Cursor Movement:** Point with your index finger.
2. **Left Click:** Pinch your thumb and index finger together.
3. **Right Click:** Pinch your thumb and middle finger together.
4. **Scroll Up/Down:** Keep your hand open and move your wrist vertically.

---

## Installation

### Prerequisites
* Python 3.9 to 3.14 installed on your system.

### Setup Instructions
1. Clone or download this repository.
2. Open your terminal in the project directory (`C:\dev\cv-guestures`).
3. Install the required dependencies using pip:
   ```bash
   pip install opencv-python mediapipe pyautogui numpy
   ```
4. **Important:** The system requires the `hand_landmarker.task` model file to run. Ensure this file is present in the same directory as `main.py`. If it's missing, you can download it directly from Google:
   [Download hand_landmarker.task](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task)

### Running the App
Execute the main script from your terminal:
```bash
python main.py
```

## Adding Custom Gestures
To add new gestures or tune the sensitivity, open `main.py` and modify the `process_gestures` function. The code is heavily commented to help you map specific finger landmark logic to PyAutoGUI keyboard/mouse commands!
