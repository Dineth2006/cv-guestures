"""The desktop window."""

import logging
import tkinter as tk
from tkinter import ttk

import cv2

from . import settings
from .hotkey import LABEL as HOTKEY_LABEL
from .hotkey import Hotkey
from .settings import CAMERA_COUNT, Settings
from .tracker import State, Tracker

POLL_MS = 33
SAVE_DELAY_MS = 500

BACKGROUND = "#f6f7f9"
TEXT = "#1c2330"
MUTED = "#5b6474"
BORDER = "#cfd5de"
ACCENT = "#1f5fbf"
ACCENT_HOVER = "#194f9f"
GREEN = "#1b7f4b"
AMBER = "#96600a"
RED = "#b3261e"

GESTURE_HELP = (
    ("Move cursor", "Point with your index finger"),
    ("Left click", "Pinch thumb and index finger"),
    ("Drag", "Keep that pinch closed and move your hand"),
    ("Right click", "Pinch thumb and middle finger"),
    ("Scroll", "Open hand, move it up or down"),
)


class App:
    def __init__(self, root):
        self.root = root
        self.tracker = None
        # The last session, which may still be releasing the camera.
        self._stopping = None
        self._settings_path = settings.default_path()
        self._pending_save = None
        self._shown_preview = None
        self._photo = None

        root.title("Gesture Control")
        root.configure(background=BACKGROUND)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)

        # Pixel sizes below are for 96 DPI; Tk only scales fonts by itself.
        self._scale = root.winfo_fpixels("1i") / 96
        self._setup_styles()
        self._build(settings.load(self._settings_path))
        self._hotkey = Hotkey(self._toggle_pause)
        if self._hotkey.available:
            self.hotkey_hint.configure(
                text=f"{HOTKEY_LABEL} pauses and resumes from any app"
            )
        else:
            self.hotkey_hint.grid_remove()
        self._refresh()

    # --- Layout ---

    def _px(self, value):
        return round(value * self._scale)

    def _setup_styles(self):
        px = self._px
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            ".",
            background=BACKGROUND,
            foreground=TEXT,
            bordercolor=BORDER,
            font=("Segoe UI", 10),
        )
        style.configure("Status.TLabel", font=("Segoe UI", 16, "bold"))
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Heading.TLabel", font=("Segoe UI", 10, "bold"))

        for name, fill, hover, text in (
            ("Start.TButton", ACCENT, ACCENT_HOVER, "white"),
            ("Stop.TButton", "white", "#e9ecf1", TEXT),
        ):
            style.configure(
                name,
                background=fill,
                foreground=text,
                bordercolor=fill if fill != "white" else BORDER,
                lightcolor=fill,
                darkcolor=fill,
                focuscolor=text,
                font=("Segoe UI", 10, "bold"),
                padding=(px(16), px(8)),
            )
            style.map(
                name,
                background=[("active", hover)],
                lightcolor=[("active", hover)],
                darkcolor=[("active", hover)],
            )

        style.configure("TCombobox", arrowsize=px(14), padding=px(4))
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", "white")],
            selectbackground=[("readonly", "white")],
            selectforeground=[("readonly", TEXT)],
        )
        style.configure("TCheckbutton", indicatorsize=px(14))
        style.map("TCheckbutton", background=[("active", BACKGROUND)])
        style.configure(
            "Horizontal.TScale",
            background=ACCENT,
            troughcolor="#dde2ea",
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            sliderlength=px(18),
        )
        style.map("Horizontal.TScale", background=[("active", ACCENT_HOVER)])

    def _build(self, saved):
        px = self._px
        page = ttk.Frame(self.root, padding=px(20))
        page.grid()
        page.columnconfigure(0, weight=1, minsize=px(400))

        header = ttk.Frame(page)
        header.grid(row=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        self.status = ttk.Label(header, style="Status.TLabel")
        self.status.grid(row=0, column=0, sticky="w")
        self.toggle_button = ttk.Button(header, width=6, command=self.toggle)
        self.toggle_button.grid(row=0, column=1, rowspan=2, sticky="ne")
        self.detail = ttk.Label(header, style="Muted.TLabel", wraplength=px(270))
        self.detail.grid(row=1, column=0, sticky="w")

        self.preview = ttk.Label(page, anchor="center")
        self.preview.grid(row=1, sticky="ew", pady=(px(16), 0))
        self.preview.grid_remove()

        ttk.Separator(page).grid(row=2, sticky="ew", pady=px(16))

        options = ttk.Frame(page)
        options.grid(row=3, sticky="ew")
        options.columnconfigure(1, weight=1)

        ttk.Label(options, text="Camera").grid(row=0, column=0, sticky="w")
        self.camera = ttk.Combobox(
            options,
            values=[f"Camera {index}" for index in range(CAMERA_COUNT)],
            state="readonly",
        )
        self.camera.current(saved.camera)
        self.camera.grid(row=0, column=1, columnspan=3, sticky="ew", padx=(px(16), 0))
        self.camera.bind("<<ComboboxSelected>>", self._camera_changed)

        ttk.Label(options, text="Cursor").grid(row=1, column=0, sticky="w")
        slider = ttk.Frame(options)
        slider.grid(row=1, column=1, sticky="ew", padx=(px(16), 0), pady=px(12))
        slider.columnconfigure(1, weight=1)
        self.smoothing = tk.DoubleVar(value=saved.smoothing)
        ttk.Label(slider, text="Fast", style="Muted.TLabel").grid(row=0, column=0)
        ttk.Scale(
            slider,
            from_=0,
            to=1,
            variable=self.smoothing,
            command=self._settings_changed,
        ).grid(row=0, column=1, sticky="ew", padx=px(8))
        ttk.Label(slider, text="Smooth", style="Muted.TLabel").grid(row=0, column=2)

        self.show_preview = tk.BooleanVar(value=saved.show_preview)
        ttk.Checkbutton(
            options,
            text="Show camera preview",
            variable=self.show_preview,
            command=self._settings_changed,
        ).grid(row=2, column=1, sticky="w", padx=(px(16), 0))

        ttk.Separator(page).grid(row=4, sticky="ew", pady=px(16))

        gestures = ttk.Frame(page)
        gestures.grid(row=5, sticky="ew")
        for row, (action, how) in enumerate(GESTURE_HELP):
            ttk.Label(gestures, text=action, style="Heading.TLabel").grid(
                row=row, column=0, sticky="w", pady=px(3)
            )
            ttk.Label(gestures, text=how, style="Muted.TLabel").grid(
                row=row, column=1, sticky="w", padx=(px(20), 0)
            )

        self.hotkey_hint = ttk.Label(page, style="Muted.TLabel")
        self.hotkey_hint.grid(row=6, sticky="w", pady=(px(12), 0))

    # --- Actions ---

    def _is_active(self):
        return self.tracker is not None and self.tracker.state in (
            State.STARTING,
            State.RUNNING,
        )

    def toggle(self):
        if self._is_active():
            self.stop()
        else:
            self.start()

    def _toggle_pause(self):
        # Runs on the hotkey thread, so it works even if the window is busy.
        tracker = self.tracker
        if tracker is not None:
            tracker.paused = not tracker.paused

    def start(self, paused=False):
        self.tracker = Tracker(
            self.camera.current(),
            self.smoothing.get(),
            self.show_preview.get(),
            paused=paused,
            previous=self._stopping,
        )
        self.tracker.start()

    def stop(self):
        if self.tracker is not None:
            self.tracker.stop()
            self._stopping = self.tracker
            self.tracker = None

    def close(self):
        self._save()
        self._hotkey.close()
        self.stop()
        if self._stopping is not None:
            # Let the camera be released, but don't hang if its driver has.
            self._stopping.join(timeout=2)
        self.root.destroy()

    def _camera_changed(self, _event):
        self.camera.selection_clear()
        if self._is_active():
            paused = self.tracker.paused
            self.stop()
            self.start(paused)
        self._save_soon()

    def _settings_changed(self, _value=None):
        if self.tracker is not None:
            self.tracker.smoothing = self.smoothing.get()
            self.tracker.show_preview = self.show_preview.get()
        self._save_soon()

    def _save_soon(self):
        # The slider reports every step, so wait until it settles.
        if self._pending_save is not None:
            self.root.after_cancel(self._pending_save)
        self._pending_save = self.root.after(SAVE_DELAY_MS, self._save)

    def _save(self):
        if self._pending_save is not None:
            self.root.after_cancel(self._pending_save)
            self._pending_save = None
        settings.save(
            Settings(
                camera=self.camera.current(),
                smoothing=self.smoothing.get(),
                show_preview=self.show_preview.get(),
            ),
            self._settings_path,
        )

    # --- Display ---

    def _refresh(self):
        self._refresh_status()
        self._refresh_preview()
        self.root.after(POLL_MS, self._refresh)

    def _refresh_status(self):
        tracker = self.tracker
        if tracker is None or tracker.state is State.STOPPED:
            status, detail, color = "Stopped", "Press Start to use your hand", TEXT
        elif tracker.state is State.FAILED:
            status, detail, color = "Can't track", tracker.error, RED
        elif tracker.state is State.STARTING:
            status, detail, color = "Starting", "Waiting for the camera", AMBER
        elif tracker.paused:
            status, color = "Paused", AMBER
            detail = f"Press {HOTKEY_LABEL} to resume"
        else:
            gesture = tracker.gesture
            detail = gesture.value if gesture else "Show your hand to the camera"
            status, color = "Running", GREEN

        self.status.configure(text=status, foreground=color)
        self.detail.configure(text=detail)
        active = self._is_active()
        self.toggle_button.configure(
            text="Stop" if active else "Start",
            style="Stop.TButton" if active else "Start.TButton",
        )

    def _refresh_preview(self):
        wanted = self.show_preview.get() and self._is_active()
        image = self.tracker.preview if wanted else None
        if image is self._shown_preview:
            return
        self._shown_preview = image
        if image is None:
            self._photo = None
            self.preview.configure(image="")
            self.preview.grid_remove()
            return
        # PPM is the one uncompressed format both OpenCV and Tk understand.
        self._photo = tk.PhotoImage(data=cv2.imencode(".ppm", image)[1].tobytes())
        self.preview.configure(image=self._photo)
        self.preview.grid()


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    root = tk.Tk()
    App(root)
    root.mainloop()
