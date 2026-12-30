"""System mouse output."""

import sys

import pyautogui

# The tracker calls these once per camera frame, so PyAutoGUI must not sleep.
pyautogui.PAUSE = 0
# The cursor legitimately reaches screen corners, which would trip the failsafe.
pyautogui.FAILSAFE = False


class SystemMouse:
    # Windows measures scrolling in 1/120ths of a wheel notch; others in lines.
    scroll_units_per_notch = 120 if sys.platform == "win32" else 1

    def screen_size(self):
        return tuple(pyautogui.size())

    def position(self):
        return tuple(pyautogui.position())

    def move_to(self, x, y):
        pyautogui.moveTo(x, y)

    def click(self, button):
        pyautogui.click(button=button)

    def press(self):
        pyautogui.mouseDown(button="left")

    def release(self):
        pyautogui.mouseUp(button="left")

    def scroll(self, units):
        pyautogui.scroll(units)
