# Gesture Control System

A desktop app that tracks your hand through a webcam and lets you move the cursor, click and scroll with gestures.

Built with **Python**, **OpenCV**, the **MediaPipe Tasks API** and **PyAutoGUI**.

## Gestures

| Action | Gesture |
| --- | --- |
| Move cursor | Point with your index finger |
| Left click | Pinch your thumb and index finger together |
| Drag | Keep that pinch closed and move your hand; open it to drop |
| Right click | Pinch your thumb and middle finger together |
| Scroll | Open your hand, all fingers straight, and move it up or down |

Make a fist to rest without moving anything. The cursor holds still while you pinch, so clicks land where you were pointing.

## Installation

You need Python 3.9 or newer. In the project folder, run:

```bash
pip install -r requirements.txt
```

The `hand_landmarker.task` model must be next to `main.py`. It is included in this repository; if it goes missing, [download it from Google](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task).

## Usage

```bash
python main.py
```

Pick a camera and press **Start**. The app keeps working while its window is in the background.

On Windows, **Ctrl+Alt+G** pauses and resumes from any app. While paused, the camera stays on but your hand does nothing.

- **Cursor** sets the balance between a fast cursor and a smooth one.
- **Show camera preview** shows what the camera sees. The rectangle marks the area that maps to your whole screen.

Your camera, cursor and preview choices are remembered in `%APPDATA%\GestureControl\settings.json` (`~/.config/GestureControl/settings.json` on other systems). Delete the file to start fresh.

## Development

| File | Purpose |
| --- | --- |
| `gesture_control/gestures.py` | Recognises gestures and decides what the mouse does |
| `gesture_control/tracker.py` | Reads the camera on a background thread |
| `gesture_control/mouse.py` | Sends mouse actions to the system |
| `gesture_control/hotkey.py` | Listens for the pause shortcut |
| `gesture_control/settings.py` | Loads and saves your choices |
| `gesture_control/app.py` | The window |

To add a gesture, extend `GestureEngine.update` in `gestures.py`. The sensitivity settings are constants at the top of that file.

Run the tests, which need no camera:

```bash
python -m unittest
```
