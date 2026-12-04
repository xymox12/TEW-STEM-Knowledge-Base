#!/usr/bin/env python3
"""export_gui.py -- Tkinter front end for export_chapter.py.

Pick the game folder, tick the chapters, choose the options and press Export.
The GUI only uses the standard library (Tkinter) plus the scripts in this
folder; the actual work is done by export_chapter.py in a subprocess, so the
window stays responsive and Cancel stops after the current step.

    python export_gui.py

The last game folder, output folder and options are remembered in
`Command_console/dump/chapters/_gui.json`.  Nothing is written into the game's
base/, virtualtextures/ or save folders.
"""
from __future__ import annotations

import functools
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
COMMAND_CONSOLE = REPO.parent
sys.path.insert(0, str(HERE))
import export_chapter as ec  # noqa: E402

DEFAULT_OUT = ec.DEFAULT_DUMP / "chapters"
CONFIG_PATH = DEFAULT_OUT / "_gui.json"
CANCEL_FILE = DEFAULT_OUT / "_cancel.request"

# The character exporter lives in the sibling repository; the GUI only calls
# its one command, so the two tabs share the same build check and cache rules.
CHAR_REPO = COMMAND_CONSOLE / "tew_character_export"
CHAR_CLI = CHAR_REPO / "scripts" / "export_character.py"
CHAR_WORK = Path(os.environ.get("TEW_WORK", COMMAND_CONSOLE / "dump" / "characters"))
CHAR_CONFIG = CHAR_WORK / "_gui.json"
CHAR_CANCEL = CHAR_WORK / "_cancel.request"
CHAR_VIEWER = CHAR_WORK / "viewer" / "index.html"
CHAR_VIEWER_SRC = CHAR_REPO / "viewer" / "index.html"

# Measured whole-folder sizes for mip-1 textures, no fly-through/collision:
# chapter 6: textures 1.45 GB + cache 0.071 + glb 0.077 + JSON; chapter 1:
# 1.17 + 0.079 + 0.086; chapter 8: 0.71 + 0.028 + 0.030.  Everything else uses
# the conservative 1.6 GB default.  The estimate is folder size, not extra
# space: unchanged steps reuse what is already there.
MEASURED_HALF_GB = {
    "an_emergency_call": 1.36,
    "remnants": 1.15,
    "losing_grip_on_ourselves": 1.62,
    "a_planted_seed_will_grow": 0.80,
}
DEFAULT_HALF_GB = 1.60
FULL_FACTOR = 3.8
OFF_GB = 0.10
JSON_GB = 0.03
FLYTHROUGH_GB = 0.40
COLLISION_GB = 0.06

# Measured character exports (mip-1 textures, unrigged + rigged + renders).
CHAR_GB = {"off": 0.010, "half": 0.060, "full": 0.180}
CHAR_SECONDS = 45

STATUS_TAG = {
    "up to date": "ok",
    "not exported": "muted",
    "incomplete": "warn",
    "failed": "bad",
    "no package": "bad",
}


def read_manifest(out_root: Path, package: str) -> dict | None:
    p = out_root / package / "manifest.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def manifest_summary(m: dict | None) -> dict:
    if not m:
        return {}
    steps = m.get("steps", {})
    p = steps.get("placements", {})
    ps = p.get("placement_stats") or {}
    r = ps.get("by_reason") or {}
    mq = m.get("material_quality") or steps.get("gltf", {}).get("material_quality") or {}
    return {
        "placements": p.get("counts", {}).get("placements"),
        "records": ps.get("records"),
        "unresolved": ps.get("unresolved_model_records"),
        "unresolved_paths": len(ps.get("unresolved_model_paths") or []),
        "heuristic": mq.get("heuristic"),
        "placeholder": mq.get("placeholder"),
        "neither": mq.get("neither_vmtr"),
        "warnings": len(m.get("warnings") or []),
        "status": m.get("status"),
        "seconds": m.get("seconds"),
        "by_reason": r,
    }


def human_gb(v: float) -> str:
    return "%.2f GB" % v


class QuietHandler(SimpleHTTPRequestHandler):
    """Serve files without writing to stderr (pythonw has no console)."""
    def log_message(self, fmt, *args):
        pass


class App(tk.Tk):
    def __init__(self, demo=None, demo_force=False, demo_open=None,
                 demo_char=None, demo_char_open=None, demo_char_assembly=None,
                 demo_char_all=False, demo_search=None):
        super().__init__()
        self.demo = demo
        self.demo_force = demo_force
        self.demo_open = demo_open
        self.demo_char = demo_char
        self.demo_char_open = demo_char_open
        self.demo_char_assembly = demo_char_assembly
        self.demo_char_all = demo_char_all
        self.demo_search = demo_search
        self.demo_char_started = False
        self.title("The Evil Within — chapter export")
        self.geometry("1220x850+60+30")
        self.minsize(1040, 720)
        # F11 switches full screen (no title bar or taskbar); Esc leaves it.
        self.bind("<F11>", lambda _e: self.attributes("-fullscreen", not self.attributes("-fullscreen")))
        self.bind("<Escape>", lambda _e: self.attributes("-fullscreen", False))
        self.q = queue.Queue()
        self.busy = False
        self.cancel = False
        self.proc = None
        self.doc = None
        self.build = None
        self.server = None
        self.server_port = None
        self.closing = False
        self.last_package = None
        self.demo_started = False
        self.char_rows = []
        self.char_doc = {}
        self.char_by_id = {}
        self.char_manifest = {}
        self.char_selected = None
        self.char_sort = ("id", False)
        self.char_busy = False
        self.char_cancel = False
        self.char_proc = None
        self.char_preview_image = None

        self.game_var = tk.StringVar()
        self.out_var = tk.StringVar(value=str(DEFAULT_OUT))
        self.textures_var = tk.StringVar(value="half")
        self.split_var = tk.BooleanVar(value=False)
        self.fly_var = tk.BooleanVar(value=False)
        self.collision_var = tk.BooleanVar(value=False)
        self.force_var = tk.BooleanVar(value=False)
        self.build_text = tk.StringVar(value="Choose the game folder (contains EvilWithin.exe).")
        self.step_text = tk.StringVar(value="idle")
        self.chapter_text = tk.StringVar(value="No export running")
        self.estimate_text = tk.StringVar(value="Select one or more chapters.")
        self.status_text = tk.StringVar(value="Ready.")
        # character tab
        self.char_search = tk.StringVar()
        self.char_family = tk.StringVar(value="all")
        self.char_spawned = tk.BooleanVar(value=True)
        self.char_chapter = tk.StringVar(value="all")
        self.char_out = tk.StringVar(value=str(CHAR_WORK))
        self.char_textures = tk.StringVar(value="half")
        self.char_attachments = tk.BooleanVar(value=False)
        self.char_variants = tk.BooleanVar(value=False)
        self.char_lods = tk.BooleanVar(value=False)
        self.char_rigged = tk.BooleanVar(value=True)
        self.char_force = tk.BooleanVar(value=False)
        self.asm_var = tk.StringVar(value="default")
        self.char_status = tk.StringVar(value="Select a character.")
        self.char_estimate = tk.StringVar(value="")
        self.asm_map = {}

        self._load_config()
        self._load_char_config()
        if demo_search:
            self.char_search.set(demo_search)
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self.poll)
        if self.game_var.get() and Path(self.game_var.get()).is_dir():
            self.after(300, lambda: self.refresh_discovery(refresh=False))
        else:
            self.append_log("Choose the game install folder, then press Refresh.")
            self.append_log("Expected: a folder containing EvilWithin.exe, base\\ and virtualtextures\\.")
        if CHAR_CLI.is_file():
            self.after(800, self.refresh_characters)

    # ------------------------------------------------------------------ theme
    DARK = {
        "bg": "#1e2227",        # window / frames
        "panel": "#262b32",     # inactive tabs, headings
        "field": "#15191e",     # entries, lists, troughs
        "fg": "#d7dde6",        # text
        "muted": "#98a2b3",     # secondary text
        "disabled": "#5f6873",
        "border": "#3a414b",
        "button": "#2f353e",
        "button_hi": "#3a424d",
        "accent": "#2f5f8f",    # selection
        "accent_hi": "#4f8fd6", # progress bar, focus
    }

    def _apply_dark_theme(self, style):
        """Dark colours for every ttk widget on the clam theme, both tabs."""
        c = self.DARK
        self.configure(background=c["bg"])
        # the Combobox drop-down is a plain Tk listbox
        self.option_add("*TCombobox*Listbox.background", c["field"])
        self.option_add("*TCombobox*Listbox.foreground", c["fg"])
        self.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        style.configure(".", background=c["bg"], foreground=c["fg"], fieldbackground=c["field"],
                        bordercolor=c["border"], lightcolor=c["bg"], darkcolor=c["bg"],
                        troughcolor=c["field"], focuscolor=c["accent_hi"],
                        selectbackground=c["accent"], selectforeground="#ffffff",
                        insertcolor=c["fg"], arrowcolor=c["fg"])
        style.map(".", foreground=[("disabled", c["disabled"])])
        for name in ("TFrame", "TLabel", "TLabelframe", "TLabelframe.Label"):
            style.configure(name, background=c["bg"], foreground=c["fg"])
        style.configure("TLabelframe", bordercolor=c["border"])
        style.configure("TButton", background=c["button"], foreground=c["fg"],
                        bordercolor=c["border"], lightcolor=c["button"], darkcolor=c["button"])
        style.map("TButton",
                  background=[("disabled", c["bg"]), ("pressed", c["accent"]), ("active", c["button_hi"])],
                  lightcolor=[("active", c["button_hi"])], darkcolor=[("active", c["button_hi"])],
                  foreground=[("disabled", c["disabled"])])
        style.configure("TEntry", fieldbackground=c["field"], foreground=c["fg"],
                        insertcolor=c["fg"], bordercolor=c["border"])
        style.map("TEntry", fieldbackground=[("readonly", c["field"]), ("disabled", c["bg"])])
        style.configure("TCombobox", fieldbackground=c["field"], background=c["button"],
                        foreground=c["fg"], arrowcolor=c["fg"], bordercolor=c["border"])
        style.map("TCombobox",
                  fieldbackground=[("readonly", c["field"]), ("disabled", c["bg"])],
                  foreground=[("readonly", c["fg"]), ("disabled", c["disabled"])],
                  selectbackground=[("readonly", c["field"])],
                  selectforeground=[("readonly", c["fg"])],
                  background=[("active", c["button_hi"])])
        for name in ("TCheckbutton", "TRadiobutton"):
            style.configure(name, background=c["bg"], foreground=c["fg"],
                            indicatorbackground=c["field"], indicatorforeground=c["fg"])
            style.map(name, background=[("active", c["bg"])],
                      indicatorbackground=[("disabled", c["bg"]), ("pressed", c["button"]),
                                           ("selected", c["accent_hi"])],
                      indicatorforeground=[("selected", "#ffffff")],
                      foreground=[("disabled", c["disabled"])])
        style.configure("TNotebook", background=c["bg"], bordercolor=c["border"])
        style.configure("TNotebook.Tab", background=c["panel"], foreground=c["muted"],
                        bordercolor=c["border"], lightcolor=c["panel"], padding=(10, 3))
        style.map("TNotebook.Tab",
                  background=[("selected", c["bg"]), ("active", c["button_hi"])],
                  foreground=[("selected", c["fg"])],
                  lightcolor=[("selected", c["bg"])])
        style.configure("Treeview", background=c["field"], fieldbackground=c["field"],
                        foreground=c["fg"], bordercolor=c["border"])
        style.map("Treeview", background=[("selected", c["accent"])],
                  foreground=[("selected", "#ffffff")])
        style.configure("Treeview.Heading", background=c["panel"], foreground=c["fg"],
                        bordercolor=c["border"], lightcolor=c["panel"], darkcolor=c["panel"],
                        relief="flat")
        style.map("Treeview.Heading", background=[("active", c["button_hi"])])
        for name in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
            style.configure(name, background=c["button"], troughcolor=c["bg"],
                            bordercolor=c["bg"], lightcolor=c["button"], darkcolor=c["button"],
                            arrowcolor=c["fg"])
            style.map(name, background=[("active", c["button_hi"])])
        style.configure("TProgressbar", background=c["accent_hi"], troughcolor=c["field"],
                        bordercolor=c["border"], lightcolor=c["accent_hi"], darkcolor=c["accent_hi"])
        style.configure("TSeparator", background=c["border"])
        self.after(50, self._dark_title_bar)

    def _dark_title_bar(self):
        """Ask Windows 10/11 for a dark title bar; silently does nothing elsewhere."""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            value = ctypes.c_int(1)
            for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (newer, older builds)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                    break
        except Exception:
            pass

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        self._apply_dark_theme(style)
        style.configure("Treeview", rowheight=22)
        style.configure("Title.TLabel", font=("Segoe UI", 11, "bold"))

        top = ttk.Frame(self, padding=(10, 8, 10, 4))
        top.grid(row=0, column=0, sticky="ew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        ttk.Label(top, text="Game install", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(top, textvariable=self.game_var, width=70).grid(row=0, column=1, sticky="we", padx=6)
        ttk.Button(top, text="Browse…", command=self.browse_game).grid(row=0, column=2, padx=2)
        ttk.Button(top, text="Refresh", command=lambda: self.refresh_discovery(False)).grid(row=0, column=3, padx=2)
        ttk.Button(top, text="Re-scan packages", command=lambda: self.refresh_discovery(True)).grid(row=0, column=4, padx=2)
        top.columnconfigure(1, weight=1)
        self.build_label = ttk.Label(top, textvariable=self.build_text, foreground="#98a2b3")
        self.build_label.grid(row=1, column=1, columnspan=4, sticky="w", padx=6, pady=(4, 0))

        self.notebook = ttk.Notebook(self)
        self.notebook.grid(row=1, column=0, sticky="nsew", padx=6, pady=(2, 0))
        chapter_tab = ttk.Frame(self.notebook)
        char_tab = ttk.Frame(self.notebook)
        self.notebook.add(chapter_tab, text="Chapters")
        self.notebook.add(char_tab, text="Characters")
        self.chapter_tab = chapter_tab
        self.char_tab = char_tab

        body = ttk.Frame(chapter_tab, padding=(4, 4, 4, 4))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        left = ttk.LabelFrame(body, text="Chapters", padding=6)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)

        cols = ("ch", "package", "title", "status", "placements", "unresolved", "heuristic", "warnings")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="extended", height=14)
        headings = {"ch": "#", "package": "package", "title": "title", "status": "status",
                    "placements": "placements", "unresolved": "unresolved", "heuristic": "heuristic",
                    "warnings": "warnings"}
        widths = {"ch": 40, "package": 170, "title": 185, "status": 118,
                  "placements": 72, "unresolved": 72, "heuristic": 70, "warnings": 60}
        for c in cols:
            self.tree.heading(c, text=headings[c])
            self.tree.column(c, width=widths[c], anchor="w" if c in ("package", "title", "status") else "center",
                             stretch=(c in ("package", "title")))
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.tag_configure("ok", foreground="#7fd18b")
        self.tree.tag_configure("muted", foreground="#98a2b3")
        self.tree.tag_configure("warn", foreground="#e0b36a")
        self.tree.tag_configure("bad", foreground="#e08a7a")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.update_estimate())
        self.tree.bind("<Double-1>", lambda e: self.show_selected_summary())

        bar = ttk.Frame(left)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Button(bar, text="Select all", command=self.select_all).pack(side="left")
        ttk.Button(bar, text="Clear", command=lambda: self.tree.selection_remove(*self.tree.selection())).pack(side="left", padx=4)
        ttk.Button(bar, text="Refresh status", command=self.refresh_status).pack(side="left", padx=4)
        ttk.Label(bar, text="Ctrl-click for several", foreground="#98a2b3").pack(side="right")

        right = ttk.LabelFrame(body, text="Options", padding=8)
        right.grid(row=0, column=1, sticky="ns")
        right.columnconfigure(1, weight=1)

        ttk.Label(right, text="Textures").grid(row=0, column=0, sticky="w")
        tex = ttk.Frame(right)
        tex.grid(row=0, column=1, sticky="w")
        self.tex_radios = []
        for i, (label, val) in enumerate((("Off", "off"), ("Half (mip 1)", "half"), ("Full (mip 0)", "full"))):
            rb = ttk.Radiobutton(tex, text=label, value=val, variable=self.textures_var,
                                 command=self.update_estimate)
            rb.grid(row=0, column=i, padx=(0, 6))
            self.tex_radios.append(rb)

        ttk.Checkbutton(right, text="Split by layer (state variants)", variable=self.split_var,
                        command=self.update_estimate).grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Checkbutton(right, text="Fly-through web glb", variable=self.fly_var,
                        command=self.update_estimate).grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Label(right, text="adds ~200–400 MB per chapter; off by default",
                  foreground="#98a2b3").grid(row=3, column=0, columnspan=2, sticky="w", padx=(22, 0))
        ttk.Checkbutton(right, text="Collision OBJ (world.dcm)", variable=self.collision_var,
                        command=self.update_estimate).grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Checkbutton(right, text="Force rebuild (ignore cache)", variable=self.force_var).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))

        ttk.Separator(right).grid(row=6, column=0, columnspan=2, sticky="ew", pady=8)
        ttk.Label(right, text="Output folder").grid(row=7, column=0, sticky="w")
        outrow = ttk.Frame(right)
        outrow.grid(row=8, column=0, columnspan=2, sticky="ew")
        outrow.columnconfigure(0, weight=1)
        ttk.Entry(outrow, textvariable=self.out_var, width=30).grid(row=0, column=0, sticky="ew")
        ttk.Button(outrow, text="…", width=3, command=self.browse_out).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(right, text="Disk").grid(row=9, column=0, sticky="nw", pady=(8, 0))
        self.est_label = ttk.Label(right, textvariable=self.estimate_text, wraplength=330,
                                   justify="left", foreground="#98a2b3")
        self.est_label.grid(row=9, column=1, sticky="w", pady=(8, 0))
        ttk.Button(right, text="Estimate disk use", command=self.update_estimate).grid(
            row=10, column=0, columnspan=2, sticky="w", pady=(6, 0))

        ttk.Separator(right).grid(row=11, column=0, columnspan=2, sticky="ew", pady=8)
        self.export_btn = ttk.Button(right, text="Export selected", command=self.start_export)
        self.export_btn.grid(row=12, column=0, columnspan=2, sticky="ew")
        self.cancel_btn = ttk.Button(right, text="Cancel after current step", command=self.request_cancel,
                                     state="disabled")
        self.cancel_btn.grid(row=13, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        ttk.Button(right, text="Open output folder", command=self.open_output).grid(
            row=14, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Button(right, text="Open in fly-through", command=self.open_flythrough).grid(
            row=15, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        ttk.Button(right, text="Open report.md", command=self.open_report).grid(
            row=16, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        bottom = ttk.Frame(self, padding=(10, 0, 10, 8))
        bottom.grid(row=2, column=0, sticky="ew")
        bottom.columnconfigure(0, weight=1)

        prog = ttk.Frame(bottom)
        prog.grid(row=0, column=0, sticky="ew")
        prog.columnconfigure(1, weight=1)
        ttk.Label(prog, textvariable=self.chapter_text).grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(prog, maximum=9, value=0)
        self.progress.grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Label(prog, textvariable=self.step_text, width=24).grid(row=0, column=2, sticky="e")

        sumbox = ttk.LabelFrame(bottom, text="Last result", padding=4)
        sumbox.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        sumbox.columnconfigure(0, weight=1)
        self.summary = tk.Text(sumbox, height=3, wrap="word", background="#0f1318", foreground="#d7dde6",
                               font=("Consolas", 9), state="disabled", relief="flat")
        self.summary.grid(row=0, column=0, sticky="ew")

        logbox = ttk.LabelFrame(bottom, text="Log", padding=4)
        logbox.grid(row=2, column=0, sticky="nsew", pady=(6, 0))
        logbox.columnconfigure(0, weight=1)
        self.log = tk.Text(logbox, height=4, wrap="none", background="#0f1318", foreground="#d7dde6",
                           insertbackground="#d7dde6", font=("Consolas", 9), state="disabled")
        self.log.grid(row=0, column=0, sticky="nsew")
        lsb = ttk.Scrollbar(logbox, orient="vertical", command=self.log.yview)
        lsb.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=lsb.set)
        ttk.Label(bottom, textvariable=self.status_text, foreground="#98a2b3").grid(
            row=3, column=0, sticky="w", pady=(4, 0))
        self._set_summary("Select one or more chapters and press Export. "
                          "Double-click a chapter to show its manifest summary here.")
        self._build_characters_tab(char_tab)

    # ---------------------------------------------------------- characters tab
    def _build_characters_tab(self, tab):
        body = ttk.Frame(tab, padding=(4, 4, 4, 4))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        left = ttk.LabelFrame(body, text="Characters", padding=6)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)

        filt = ttk.Frame(left)
        filt.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(filt, text="Search").pack(side="left")
        e = ttk.Entry(filt, textvariable=self.char_search, width=22)
        e.pack(side="left", padx=(4, 8))
        e.bind("<KeyRelease>", lambda _e: self.apply_char_filters())
        ttk.Label(filt, text="Family").pack(side="left")
        fam = ttk.Combobox(filt, textvariable=self.char_family, width=8,
                           values=["all", "pl", "em", "np", "am", "zz", "zb"],
                           state="readonly")
        fam.pack(side="left", padx=(4, 8))
        fam.bind("<<ComboboxSelected>>", lambda _e: self.apply_char_filters())
        ttk.Checkbutton(filt, text="spawned only", variable=self.char_spawned,
                        command=self.apply_char_filters).pack(side="left")
        ttk.Label(filt, text="Chapter").pack(side="left", padx=(8, 0))
        chap = ttk.Combobox(filt, textvariable=self.char_chapter, width=7,
                            values=["all"] + [str(i) for i in range(1, 16)] + ["4-5"],
                            state="readonly")
        chap.pack(side="left", padx=(4, 8))
        chap.bind("<<ComboboxSelected>>", lambda _e: self.apply_char_filters())
        ttk.Button(filt, text="Refresh", command=self.refresh_characters).pack(side="right")
        ttk.Button(filt, text="Export all…", command=self.start_char_all).pack(
            side="right", padx=(0, 4))

        cols = ("id", "name", "class", "entitydef", "chapters", "spawns", "status")
        self.char_tree = ttk.Treeview(left, columns=cols, show="headings",
                                      selectmode="browse", height=18)
        heads = {"id": "id", "name": "name", "class": "class",
                 "entitydef": "entityDef", "chapters": "chapters",
                 "spawns": "spawns", "status": "status"}
        widths = {"id": 78, "name": 118, "class": 170, "entitydef": 170,
                  "chapters": 60, "spawns": 50, "status": 108}
        for c in cols:
            self.char_tree.heading(c, text=heads[c],
                                   command=lambda cc=c: self.sort_characters(cc))
            self.char_tree.column(c, width=widths[c], anchor="w",
                                  stretch=(c in ("name", "class", "entitydef", "status")))
        self.char_tree.grid(row=1, column=0, sticky="nsew")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.char_tree.yview)
        sb.grid(row=1, column=1, sticky="ns")
        self.char_tree.configure(yscrollcommand=sb.set)
        sbx = ttk.Scrollbar(left, orient="horizontal", command=self.char_tree.xview)
        sbx.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.char_tree.configure(xscrollcommand=sbx.set)
        bar = ttk.Frame(left)
        bar.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.char_export_btn = ttk.Button(bar, text="Export selected",
                                          command=self.start_char_export)
        self.char_export_btn.pack(side="left")
        self.char_cancel_btn = ttk.Button(bar, text="Cancel", width=8,
                                          command=self.request_char_cancel,
                                          state="disabled")
        self.char_cancel_btn.pack(side="left", padx=(4, 8))
        ttk.Button(bar, text="Open folder", command=self.open_char_output).pack(side="left")
        ttk.Button(bar, text="Viewer", command=self.open_char_viewer).pack(side="left", padx=4)
        ttk.Button(bar, text="Report", command=self.open_char_report).pack(side="left")
        for tag, colour in (("ok", "#7fd18b"), ("muted", "#98a2b3"),
                            ("warn", "#e0b36a"), ("bad", "#e08a7a")):
            self.char_tree.tag_configure(tag, foreground=colour)
        self.char_tree.bind("<<TreeviewSelect>>", lambda _e: self.select_character())
        self.char_tree.bind("<Double-1>", lambda _e: self.start_char_export())

        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="ns")
        right.columnconfigure(0, weight=1)

        det = ttk.LabelFrame(right, text="Details", padding=6)
        det.grid(row=0, column=0, sticky="ew")
        det.columnconfigure(0, weight=1)
        self.char_details = tk.Text(det, height=9, width=52, wrap="word",
                                    background="#0f1318", foreground="#d7dde6",
                                    font=("Consolas", 9), state="disabled", relief="flat")
        self.char_details.grid(row=0, column=0, sticky="ew")
        dsb = ttk.Scrollbar(det, orient="vertical", command=self.char_details.yview)
        dsb.grid(row=0, column=1, sticky="ns")
        self.char_details.configure(yscrollcommand=dsb.set)

        prev = ttk.LabelFrame(right, text="Preview", padding=6)
        prev.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.char_preview = ttk.Label(prev, text="No contact sheet yet.",
                                      anchor="center")
        self.char_preview.pack(fill="x")

        opts = ttk.LabelFrame(right, text="Options", padding=6)
        opts.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        opts.columnconfigure(1, weight=1)
        ttk.Label(opts, text="Assembly").grid(row=0, column=0, sticky="w")
        self.asm_combo = ttk.Combobox(opts, textvariable=self.asm_var, width=40,
                                      state="readonly", values=["default"])
        self.asm_combo.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.asm_combo.bind("<<ComboboxSelected>>", lambda _e: self.select_character())
        ttk.Checkbutton(opts, text="attachments", variable=self.char_attachments).grid(
            row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Checkbutton(opts, text="variants", variable=self.char_variants).grid(
            row=1, column=1, sticky="w", pady=(4, 0))
        ttk.Checkbutton(opts, text="LODs", variable=self.char_lods).grid(
            row=2, column=0, sticky="w")
        ttk.Checkbutton(opts, text="rigged", variable=self.char_rigged).grid(
            row=2, column=1, sticky="w")
        ttk.Checkbutton(opts, text="force rebuild", variable=self.char_force).grid(
            row=3, column=0, sticky="w")
        tex = ttk.Frame(opts)
        tex.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(tex, text="Textures").pack(side="left")
        for label, val in (("Off", "off"), ("Half", "half"), ("Full", "full")):
            ttk.Radiobutton(tex, text=label, value=val,
                            variable=self.char_textures).pack(side="left", padx=(6, 0))


    # --------------------------------------------------------------- config
    def _load_config(self):
        try:
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            cfg = {}
        self.game_var.set(cfg.get("game", ""))
        self.out_var.set(cfg.get("out", str(DEFAULT_OUT)))
        self.textures_var.set(cfg.get("textures", "half"))
        self.split_var.set(bool(cfg.get("split_by_layer", False)))
        self.fly_var.set(bool(cfg.get("flythrough", False)))
        self.collision_var.set(bool(cfg.get("collision", False)))
        self.force_var.set(bool(cfg.get("force", False)))

    def _save_config(self):
        cfg = {
            "game": self.game_var.get().strip(),
            "out": self.out_var.get().strip(),
            "textures": self.textures_var.get(),
            "split_by_layer": bool(self.split_var.get()),
            "flythrough": bool(self.fly_var.get()),
            "collision": bool(self.collision_var.get()),
            "force": bool(self.force_var.get()),
        }
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            CONFIG_PATH.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        except OSError:
            pass

    def _load_char_config(self):
        try:
            cfg = json.loads(CHAR_CONFIG.read_text(encoding="utf-8-sig"))
        except Exception:
            cfg = {}
        self.char_out.set(cfg.get("out", str(CHAR_WORK)))
        self.char_textures.set(cfg.get("textures", "half"))
        self.char_attachments.set(bool(cfg.get("attachments", False)))
        self.char_variants.set(bool(cfg.get("variants", False)))
        self.char_lods.set(bool(cfg.get("lods", False)))
        self.char_rigged.set(bool(cfg.get("rigged", True)))
        self.char_force.set(bool(cfg.get("force", False)))
        self.char_search.set(cfg.get("search", ""))
        self.char_family.set(cfg.get("family", "all"))
        self.char_spawned.set(bool(cfg.get("spawned", True)))
        self.char_chapter.set(cfg.get("chapter", "all"))
        self.asm_var.set(cfg.get("assembly", "default"))
        self.last_char = cfg.get("character")

    def _save_char_config(self):
        cfg = {
            "out": self.char_out.get().strip(),
            "textures": self.char_textures.get(),
            "attachments": bool(self.char_attachments.get()),
            "variants": bool(self.char_variants.get()),
            "lods": bool(self.char_lods.get()),
            "rigged": bool(self.char_rigged.get()),
            "force": bool(self.char_force.get()),
            "search": self.char_search.get(),
            "family": self.char_family.get(),
            "spawned": bool(self.char_spawned.get()),
            "chapter": self.char_chapter.get(),
            "assembly": self.asm_var.get(),
            "character": self.char_selected or self.last_char,
        }
        try:
            CHAR_CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CHAR_CONFIG.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        except OSError:
            pass

    # ---------------------------------------------------------- characters data
    def refresh_characters(self):
        if self.char_busy:
            return
        if not CHAR_CLI.is_file():
            messagebox.showerror("Characters", "Character exporter not found:\n%s" % CHAR_CLI)
            return
        self.char_busy = True
        self.char_status.set("Loading the character table…")
        self.append_log("Loading the character list…")
        self.char_export_btn.configure(state="disabled")
        tmp = CHAR_WORK / "_list.json"
        tmp.parent.mkdir(parents=True, exist_ok=True)

        def work():
            cmd = [sys.executable, str(CHAR_CLI), "--list", "--json", str(tmp)]
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            try:
                p = subprocess.run(cmd, cwd=str(CHAR_REPO), stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True,
                                   encoding="utf-8", errors="replace",
                                   creationflags=flags)
                if p.returncode != 0:
                    self.q.put(("char_error", "export_character --list failed:\n" +
                                (p.stdout or "")[-2000:]))
                    return
                rows = json.loads(tmp.read_text(encoding="utf-8"))
                doc = json.loads((CHAR_WORK / "_inventory" / "characters.json")
                                 .read_text(encoding="utf-8"))
                self.q.put(("char_rows", rows, doc))
            except Exception as exc:
                self.q.put(("char_error", "%s: %s" % (type(exc).__name__, exc)))

        threading.Thread(target=work, daemon=True).start()

    def on_char_rows(self, rows, doc):
        self.char_busy = False
        self.char_rows = rows
        self.char_doc = doc
        self.char_by_id = {r["id"]: r for r in rows}
        self.apply_char_filters()
        if self.last_char and self.last_char in self.char_by_id:
            self.char_tree.selection_set(self.last_char)
            self.char_tree.see(self.last_char)
        self.char_status.set("%d character(s); %d spawned."
                             % (len(rows), sum(1 for r in rows if r["spawns"])))
        self.append_log("Characters: %d rows loaded." % len(rows))
        self.char_export_btn.configure(state="normal")
        target = self.demo_char or self.demo_char_open
        if target and not self.demo_char_started:
            self.demo_char_started = True
            if target not in {r["id"] for r in getattr(self, "char_filtered", [])}:
                self.char_search.set("")
                self.apply_char_filters()
            if target in self.char_by_id:
                self.notebook.select(self.char_tab)
                self.char_selected = target
                self.last_char = target
                self.char_tree.selection_set(target)
                self.select_character()
                if self.demo_char_assembly:
                    for label, name in self.asm_map.items():
                        if name == self.demo_char_assembly:
                            self.asm_var.set(label)
                            self.select_character()
                            break
                self.append_log("Demo mode: %s." % target)
                if self.demo_char_open:
                    self.after(700, self.open_char_viewer)
                else:
                    self.after(500, self.start_char_export)
        elif self.demo_char_all and not self.demo_char_started:
            self.demo_char_started = True
            self.notebook.select(self.char_tab)
            self.after(600, lambda: self.start_char_all(confirm=False))

    def apply_char_filters(self):
        if not hasattr(self, "char_tree"):
            return
        rows = list(self.char_rows)
        q = self.char_search.get().strip().lower()
        if q:
            rows = [r for r in rows if q in r["id"] or q in r["name"].lower()
                    or q in r["class"].lower() or q in r["entitydef"].lower()]
        fam = self.char_family.get()
        if fam and fam != "all":
            rows = [r for r in rows if r["id"][:2] == fam or r["family"] == fam]
        if self.char_spawned.get():
            rows = [r for r in rows if r["spawns"] > 0]
        chap = self.char_chapter.get()
        if chap and chap != "all":
            rows = [r for r in rows if chap in r["chapters"]]
        col, rev = self.char_sort
        rows.sort(key=lambda r: (r[col] if not isinstance(r[col], (list, tuple))
                                 else ",".join(r[col])), reverse=rev)
        self.char_filtered = rows
        sel = self.char_tree.selection()
        keep = sel[0] if sel else self.char_selected
        self.char_tree.delete(*self.char_tree.get_children())
        for r in rows:
            tag = ("ok" if r["status"] == "up to date" else
                   "bad" if r["status"] == "failed" else
                   "warn" if r["status"].startswith("stale") else "muted")
            self.char_tree.insert("", "end", iid=r["id"], tags=(tag,), values=(
                r["id"], r["name"], r["class"], r["entitydef"],
                ",".join(r["chapters"]), r["spawns"], r["status"]))
        if keep and keep in self.char_by_id and self.char_tree.exists(keep):
            self.char_tree.selection_set(keep)
        elif rows:
            self.char_tree.selection_set(rows[0]["id"])
        self.select_character()

    def sort_characters(self, col):
        if self.char_sort[0] == col:
            self.char_sort = (col, not self.char_sort[1])
        else:
            self.char_sort = (col, False)
        self.apply_char_filters()

    def _char_entry(self, cid=None):
        cid = cid or self.char_selected
        return (self.char_doc.get("characters") or {}).get(cid) if cid else None

    def _char_manifest(self, cid=None):
        cid = cid or self.char_selected
        if not cid:
            return {}
        p = Path(self.char_out.get().strip() or CHAR_WORK) / cid / "manifest.json"
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def select_character(self):
        sel = self.char_tree.selection() if hasattr(self, "char_tree") else ()
        if not sel:
            return
        cid = sel[0]
        self.char_selected = cid
        entry = self._char_entry(cid) or {}
        m = self._char_manifest(cid)
        self._fill_assemblies(entry)
        lines = [
            "%s  %s" % (cid, entry.get("display_name") or ""),
            "class: %s" % (entry.get("entity_class")
                           or entry.get("entity_class_reason") or "—"),
            "entityDef: %s" % (entry.get("entitydef") or "—"),
            "family: %s   chapters: %s   spawns: %s" % (
                entry.get("family"), ", ".join(str(x) for x in entry.get("chapters", [])) or "—",
                sum((entry.get("spawns") or {}).values())),
            "meshes: %d (%s)" % (len(entry.get("meshes", {})),
                                 entry.get("default_mesh") or "—"),
            "variants: %s" % (", ".join(entry.get("variants") or []) or "—"),
            "LODs: %s" % (", ".join(entry.get("lods") or []) or "—"),
            "materials: %d" % len(entry.get("export_materials") or []),
            "assemblies: %d" % len(entry.get("assemblies") or []),
            "attachments: %s" % (", ".join(a.get("item", "") for a in
                                           (entry.get("attachments") or [])) or "—"),
        ]
        mb = (m.get("materials") or {})
        if mb:
            lines.append("placeholders: %s %s" % (
                mb.get("placeholders", 0),
                ("(" + ", ".join("%s %d" % kv for kv in
                                 sorted((mb.get("placeholder_causes") or {}).items())) + ")")
                if mb.get("placeholder_causes") else ""))
            if mb.get("cutouts"):
                lines.append("coverage cut-outs: " + ", ".join(
                    x.rsplit("/", 1)[-1] for x in mb["cutouts"]))
        if cid == "pl0000":
            lines.append("helpers: Sebastian's parsed rules (kept)")
        else:
            lines.append("helpers: bind pose this stage (expressions not applied)")
        if m:
            lines.append("last export: %s, %.1f s, status %s" % (
                m.get("generated", "?"),
                m.get("export_seconds") or m.get("seconds") or 0,
                m.get("status")))
            lines.append("glb: " + ", ".join(
                "%s %s" % (g.get("label"), human_gb(
                    ((Path(g["unrigged"]).stat().st_size if g.get("unrigged") and
                      Path(g["unrigged"]).is_file() else 0) +
                     (Path(g["rigged"]).stat().st_size if g.get("rigged") and
                      Path(g["rigged"]).is_file() else 0)) / 1e9))
                for g in (m.get("glbs") or [])))
        else:
            lines.append("last export: —")
        est = CHAR_GB.get(self.char_textures.get(), 0.06)
        self.char_estimate.set("Disk estimate for this id: about %.2f GB "
                               "(textures %s), ~%d s."
                               % (est, self.char_textures.get(), CHAR_SECONDS))
        self._set_char_details("\n".join(lines + [
            "disk estimate: about %.2f GB (textures %s), ~%d s"
            % (est, self.char_textures.get(), CHAR_SECONDS)]))
        self._load_char_preview(cid)
        self._save_char_config()
        self._set_summary("%s %s\nclass %s · meshes %d · materials %d\nlast export: %s"
                          % (cid, entry.get("display_name") or "",
                             entry.get("entity_class")
                             or entry.get("entity_class_reason") or "—",
                             len(entry.get("meshes", {})),
                             len(entry.get("export_materials") or []),
                             (m.get("generated") if m else "—")))

    def _fill_assemblies(self, entry):
        labels = ["default"]
        self.asm_map = {"default": "default"}
        for a in entry.get("assemblies") or []:
            if a.get("name") == "default":
                continue
            label = "%s  [%d rec, ch %s]" % (
                a["name"], a.get("records") or 0,
                ",".join(str(x) for x in a.get("chapters") or []) or "—")
            labels.append(label)
            self.asm_map[label] = a["name"]
        self.asm_combo.configure(values=labels)
        if self.asm_var.get() not in labels:
            self.asm_var.set("default")

    def _set_char_details(self, text):
        self.char_details.configure(state="normal")
        self.char_details.delete("1.0", "end")
        self.char_details.insert("1.0", text)
        self.char_details.configure(state="disabled")

    def _load_char_preview(self, cid):
        p = Path(self.char_out.get().strip() or CHAR_WORK) / cid / "renders" / "contact_sheet.png"
        if not p.is_file():
            self.char_preview.configure(image="", text="No contact sheet yet.")
            self.char_preview_image = None
            return
        try:
            from PIL import Image, ImageTk
            im = Image.open(p).convert("RGB")
            im.thumbnail((380, 80))
            self.char_preview_image = ImageTk.PhotoImage(im)
            self.char_preview.configure(image=self.char_preview_image, text="")
        except Exception:
            self.char_preview.configure(image="", text="contact sheet: %s" % p)

    def browse_char_out(self):
        p = filedialog.askdirectory(title="Character output root")
        if p:
            self.char_out.set(str(Path(p)))
            self.select_character()

    # ---------------------------------------------------------- characters run
    def _char_common_args(self, batch=False):
        a = [sys.executable, str(CHAR_CLI)]
        if batch:
            a += ["--all", "--resume"]
            if self.char_family.get() != "all":
                a += ["--family", self.char_family.get()]
            if self.char_spawned.get():
                a.append("--spawned")
            if self.char_search.get().strip():
                a += ["--search", self.char_search.get().strip()]
            if self.char_chapter.get() != "all":
                a += ["--chapter", self.char_chapter.get()]
        else:
            a += ["--character", self.char_selected]
            asm = self.asm_map.get(self.asm_var.get(), self.asm_var.get())
            if asm and asm != "default":
                a += ["--assembly", asm]
        if self.char_attachments.get():
            a.append("--attachments")
        if self.char_variants.get():
            a.append("--variants")
        if self.char_lods.get():
            a.append("--lods")
        a += ["--textures", self.char_textures.get()]
        a.append("--rigged" if self.char_rigged.get() else "--no-rigged")
        if self.char_force.get():
            a.append("--force")
        a += ["--out", self.char_out.get().strip() or str(CHAR_WORK)]
        a += ["--cancel-file", str(CHAR_CANCEL)]
        return a

    def start_char_export(self):
        if self.char_busy:
            return
        if not self.char_selected:
            messagebox.showinfo("Character", "Select a character first.")
            return
        if not CHAR_CLI.is_file():
            messagebox.showerror("Character", "Character exporter not found:\n%s" % CHAR_CLI)
            return
        self._save_char_config()
        try:
            CHAR_CANCEL.unlink()
        except FileNotFoundError:
            pass
        self.char_busy = True
        self.char_cancel = False
        self.char_export_btn.configure(state="disabled")
        self.char_cancel_btn.configure(state="normal")
        self.progress.configure(maximum=14, value=0)
        self.step_text.set("starting…")
        self.append_log("=" * 78)
        cmd = self._char_common_args(False)
        self.append_log("$ " + subprocess.list2cmdline(cmd))
        self.char_status.set("Exporting %s…" % self.char_selected)
        self.chapter_text.set("Character: %s" % self.char_selected)
        threading.Thread(target=self._char_worker, args=(cmd, False),
                         daemon=True).start()

    def start_char_all(self, confirm=True):
        if self.char_busy:
            return
        rows = getattr(self, "char_filtered", []) or []
        if not rows:
            messagebox.showinfo("Characters", "No characters match the filters.")
            return
        est = len(rows) * CHAR_GB.get(self.char_textures.get(), 0.06)
        mins = len(rows) * CHAR_SECONDS / 60.0
        free = self.free_gb()
        if confirm and not messagebox.askyesno(
                "Export all characters",
                "%d character(s) matching the filters.\n\n"
                "Estimated disk: %.1f GB (textures %s)\n"
                "Estimated time: about %.0f min\n"
                "Free on the output drive: %.1f GB\n\n"
                "Up-to-date ids are skipped; the run is resumable and can be "
                "cancelled between ids." %
                (len(rows), est, self.char_textures.get(), mins, free)):
            return
        self._save_char_config()
        try:
            CHAR_CANCEL.unlink()
        except FileNotFoundError:
            pass
        self.char_busy = True
        self.char_cancel = False
        self.char_export_btn.configure(state="disabled")
        self.char_cancel_btn.configure(state="normal")
        self.progress.configure(maximum=len(rows), value=0)
        cmd = self._char_common_args(True)
        self.append_log("=" * 78)
        self.append_log("$ " + subprocess.list2cmdline(cmd))
        self.char_status.set("Batch: %d character(s), about %.1f GB…" % (len(rows), est))
        self.chapter_text.set("Character batch: %d ids" % len(rows))
        threading.Thread(target=self._char_worker, args=(cmd, True),
                         daemon=True).start()

    def _char_worker(self, cmd, batch):
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            proc = subprocess.Popen(cmd, cwd=str(CHAR_REPO), stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, bufsize=1,
                                    encoding="utf-8", errors="replace",
                                    creationflags=flags)
        except Exception as exc:
            self.q.put(("char_error", "Could not start export_character.py: %s" % exc))
            return
        self.char_proc = proc
        for line in proc.stdout:
            line = line.rstrip()
            self.q.put(("char_log", line))
            m = re.match(r"\[(\d+)/(\d+)\]\s+(\S+)\s+(running|cached|disabled|skipped)", line)
            if m:
                self.q.put(("char_step", int(m.group(1)), int(m.group(2)),
                            m.group(3), m.group(4)))
                continue
            m = re.match(r"\[batch\]\s+(\d+)/(\d+)\s+(\S+)", line)
            if m:
                self.q.put(("char_batch", int(m.group(1)), int(m.group(2)), m.group(3)))
        rc = proc.wait()
        self.char_proc = None
        self.q.put(("char_done", rc, batch))
        self.q.put(("char_run_done", rc, batch))

    def request_char_cancel(self):
        if not self.char_busy:
            return
        self.char_cancel = True
        self.char_cancel_btn.configure(state="disabled")
        try:
            CHAR_CANCEL.parent.mkdir(parents=True, exist_ok=True)
            CHAR_CANCEL.write_text("cancel\n", encoding="utf-8")
        except OSError:
            pass
        self.append_log("Cancel requested; the current step finishes, then the export stops.")
        self.char_status.set("Cancel requested — waiting for the current step…")

    def open_char_output(self):
        if not self.char_selected:
            return
        p = Path(self.char_out.get().strip() or CHAR_WORK) / self.char_selected
        if not p.is_dir():
            messagebox.showinfo("Output", "%s does not exist yet." % p)
            return
        try:
            os.startfile(str(p))
        except OSError as exc:
            messagebox.showerror("Open folder", str(exc))

    def open_char_report(self):
        if not self.char_selected:
            return
        p = Path(self.char_out.get().strip() or CHAR_WORK) / self.char_selected / "report.md"
        if not p.is_file():
            messagebox.showinfo("Report", "%s does not exist yet." % p)
            return
        try:
            os.startfile(str(p))
        except OSError as exc:
            messagebox.showerror("Open report", str(exc))

    def open_char_viewer(self):
        if not self.char_selected:
            return
        glb = (Path(self.char_out.get().strip() or CHAR_WORK) / self.char_selected /
               "out" / self.char_selected)
        if self.char_attachments.get():
            glb = glb.with_name(self.char_selected + "_attachments")
        rigged = glb.with_name(glb.name + "_rigged.glb")
        plain = glb.with_suffix(".glb")
        model = rigged if rigged.is_file() else plain
        if not model.is_file():
            messagebox.showinfo("Viewer", "Export %s first." % self.char_selected)
            return
        try:
            CHAR_VIEWER.parent.mkdir(parents=True, exist_ok=True)
            if CHAR_VIEWER_SRC.is_file():
                shutil.copyfile(CHAR_VIEWER_SRC, CHAR_VIEWER)
            if not (CHAR_VIEWER.parent / "lib").is_dir():
                subprocess.run([sys.executable,
                                str(CHAR_REPO / "scripts" / "build_viewer.py")],
                               cwd=str(CHAR_REPO), check=True)
        except Exception as exc:
            messagebox.showerror("Viewer", "Could not stage the viewer: %s" % exc)
            return
        if self.server is None:
            handler = functools.partial(QuietHandler, directory=str(COMMAND_CONSOLE))
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            self.server_port = self.server.server_address[1]
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        try:
            rel = os.path.relpath(model, CHAR_VIEWER.parent).replace("\\", "/")
        except ValueError:
            rel = "/" + os.path.relpath(model, COMMAND_CONSOLE).replace("\\", "/")
        q = {"glb": rel, "title": "%s %s" % (
            self.char_selected, (self.char_by_id.get(self.char_selected) or {}).get("name", ""))}
        url = ("http://127.0.0.1:%d/%s/viewer/index.html?%s"
               % (self.server_port, os.path.relpath(CHAR_WORK, COMMAND_CONSOLE)
                  .replace("\\", "/"), urllib.parse.urlencode(q)))
        self.append_log("Opening " + url)
        webbrowser.open(url)
        self.char_status.set("Character viewer opened.")

    def append_log(self, line: str):
        self.log.configure(state="normal")
        self.log.insert("end", line.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_summary(self, text: str):
        self.summary.configure(state="normal")
        self.summary.delete("1.0", "end")
        if text:
            self.summary.insert("1.0", text)
        self.summary.configure(state="disabled")

    def selected_packages(self):
        return [iid for iid in self.tree.selection() if iid in self.tree.get_children()]

    def chapter_by_package(self, package):
        if not self.doc:
            return None
        for c in self.doc["chapters"]:
            if c["package"] == package:
                return c
        return None

    def out_root(self) -> Path:
        return Path(self.out_var.get().strip() or str(DEFAULT_OUT)).expanduser().resolve()

    def free_gb(self) -> float:
        p = self.out_root()
        while not p.exists() and p != p.parent:
            p = p.parent
        try:
            return shutil.disk_usage(str(p)).free / 1e9
        except OSError:
            return 0.0

    def estimate_gb(self, packages):
        total = 0.0
        for pkg in packages:
            if self.textures_var.get() == "off":
                base = OFF_GB
            else:
                base = MEASURED_HALF_GB.get(pkg, DEFAULT_HALF_GB)
                if self.textures_var.get() == "full":
                    base *= FULL_FACTOR
            total += base + JSON_GB
            if self.fly_var.get():
                total += FLYTHROUGH_GB
            if self.collision_var.get():
                total += COLLISION_GB
        return total

    def update_estimate(self):
        pkgs = self.selected_packages()
        if not pkgs:
            self.estimate_text.set("Select one or more chapters.")
            self.est_label.configure(foreground="#98a2b3")
            return
        est = self.estimate_gb(pkgs)
        free = self.free_gb()
        text = ("%d chapter%s: about %s total\nfree on the output drive: %s\n"
                "existing outputs are reused; unchanged steps add nothing."
                % (len(pkgs), "" if len(pkgs) == 1 else "s", human_gb(est), human_gb(free)))
        self.estimate_text.set(text)
        self.est_label.configure(foreground=("#e08a7a" if est > free * 0.98 else "#7fd18b"))

    def select_all(self):
        self.tree.selection_set(self.tree.get_children())
        self.update_estimate()

    def refresh_status(self):
        if not self.doc:
            return
        for ch in self.doc["chapters"]:
            self._set_row(ch)
        self.update_estimate()
        self.status_text.set("Status refreshed from the manifests.")

    # ------------------------------------------------------------- discovery
    def browse_game(self):
        p = filedialog.askdirectory(title="Game install (contains EvilWithin.exe)")
        if p:
            self.game_var.set(str(Path(p)))
            self.refresh_discovery(False)

    def browse_out(self):
        p = filedialog.askdirectory(title="Output folder")
        if p:
            self.out_var.set(str(Path(p)))
            self.update_estimate()

    def refresh_discovery(self, refresh: bool):
        if self.busy:
            return
        game = Path(self.game_var.get().strip()).expanduser()
        if not game.is_dir():
            messagebox.showerror("Game folder", "Choose a folder containing EvilWithin.exe, base/ and virtualtextures/.")
            return
        self.busy = True
        self.export_btn.configure(state="disabled")
        self.build_text.set("Checking build and packages…")
        self.status_text.set("Scanning %s …" % game)
        self.append_log("Scanning %s%s" % (game, " (forced re-scan)" if refresh else ""))
        self._save_config()

        def work():
            try:
                build = ec.build_info(game)
                doc = ec.discover_chapters(
                    game, build, refresh=refresh,
                    progress=lambda i, n, pkg: self.q.put(("scan", i, n, pkg)))
                self.q.put(("discovery", build, doc))
            except Exception as exc:
                self.q.put(("error", "%s: %s" % (type(exc).__name__, exc)))

        threading.Thread(target=work, daemon=True).start()

    def on_discovery(self, build, doc):
        self.busy = False
        self.build = build
        self.doc = doc
        if build["textures_available"]:
            self.build_text.set("✓ known build: %s" % build["exe"]["build"])
            self.build_label.configure(foreground="#7fd18b")
            for rb in self.tex_radios:
                rb.configure(state="normal")
        else:
            self.build_text.set("⚠ unknown build — textures unavailable; geometry will still export")
            self.build_label.configure(foreground="#e0b36a")
            self.textures_var.set("off")
            for rb in self.tex_radios:
                rb.configure(state="disabled")
            self.append_log("WARNING: EvilWithin.exe sha256 %s is not a known build; textures are disabled."
                            % build["exe"]["sha256"])
        self.tree.delete(*self.tree.get_children())
        for ch in doc["chapters"]:
            self._insert_row(ch)
        self.export_btn.configure(state="normal")
        present = sum(1 for c in doc["chapters"] if c["present"])
        self.status_text.set("%d main-game packages found." % present)
        self.append_log("Found %d main-game packages; build %s." % (present, build["exe"]["build"]))
        self.update_estimate()
        if self.demo and not self.demo_started:
            self.demo_started = True
            if self.tree.exists(self.demo):
                self.tree.selection_set(self.demo)
                if self.demo_force:
                    self.force_var.set(True)
                self.update_estimate()
                self.append_log("Demo mode: starting %s%s." % (self.demo, " (force)" if self.demo_force else ""))
                self.after(500, self.start_export)
        if self.demo_open and not self.demo_started:
            self.demo_started = True
            if self.tree.exists(self.demo_open):
                self.tree.selection_set(self.demo_open)
                self.append_log("Demo mode: opening %s in the fly-through." % self.demo_open)
                self.after(700, self.open_flythrough)

    def _insert_row(self, ch):
        iid = ch["package"]
        self.tree.insert("", "end", iid=iid, values=self._row_values(ch))

    def _row_values(self, ch):
        m = read_manifest(self.out_root(), ch["package"])
        s = manifest_summary(m)
        status = ec.chapter_status(self.out_root(), ch, self.build) if ch["present"] else "no package"
        vals = ("/".join(map(str, ch["numbers"])), ch["package"],
                " / ".join(ch["titles"]), status,
                s.get("placements", "-"), s.get("unresolved", "-"),
                s.get("heuristic", "-"), s.get("warnings", "-"))
        return vals

    def _set_row(self, ch):
        iid = ch["package"]
        if not self.tree.exists(iid):
            return
        vals = self._row_values(ch)
        self.tree.item(iid, values=vals)
        status = vals[3]
        tag = STATUS_TAG.get(status.split(" (")[0], "warn" if status.startswith("outdated") else "muted")
        self.tree.item(iid, tags=(tag,))

    def show_selected_summary(self):
        pkgs = self.selected_packages()
        if len(pkgs) == 1:
            self.show_summary(pkgs[0])

    def show_summary(self, package):
        ch = self.chapter_by_package(package)
        m = read_manifest(self.out_root(), package)
        s = manifest_summary(m)
        if not ch:
            return
        title = "Chapter %s — %s" % ("/".join(map(str, ch["numbers"])), " / ".join(ch["titles"]))
        if not m:
            self._set_summary("%s\nnot exported yet." % title)
            return
        r = s.get("by_reason") or {}
        lines = [
            title,
            "placements %s / %s records · unresolved models %s (%s paths)"
            % (s.get("placements"), s.get("records"), s.get("unresolved"), s.get("unresolved_paths")),
            "materials: %s heuristic (of which %s placeholder) · %s neither VMTR"
            % (s.get("heuristic"), s.get("placeholder"), s.get("neither")),
            "warnings %s · status %s · %.1f s"
            % (s.get("warnings"), ec.chapter_status(self.out_root(), ch, self.build), s.get("seconds") or 0),
        ]
        if r:
            lines.append("reasons: placed %s · class %s · no model %s · unresolved %s · duplicate %s · other %s"
                         % (r.get("placed"), r.get("non_render_class"), r.get("no_model"),
                            r.get("unresolved_model"), r.get("duplicate"), r.get("other")))
        self._set_summary("\n".join(lines))
        self.last_package = package

    # ---------------------------------------------------------------- export
    def start_export(self):
        if self.busy:
            return
        if not self.doc:
            messagebox.showinfo("No chapters", "Choose the game folder and press Refresh first.")
            return
        pkgs = self.selected_packages()
        if not pkgs:
            messagebox.showinfo("No chapters selected", "Select one or more chapters (Ctrl-click for several).")
            return
        chapters = [self.chapter_by_package(p) for p in pkgs]
        chapters = [c for c in chapters if c and c["present"]]
        if not chapters:
            messagebox.showerror("No package", "The selected chapters have no package in this install.")
            return
        est = self.estimate_gb([c["package"] for c in chapters])
        free = self.free_gb()
        if est > free * 0.98:
            if not messagebox.askyesno(
                    "Low disk space",
                    "Estimated %s for the selected chapters, but only %s is free on the output drive.\n\n"
                    "Continue anyway?" % (human_gb(est), human_gb(free))):
                return
        self._save_config()
        try:
            CANCEL_FILE.unlink()
        except FileNotFoundError:
            pass
        self.cancel = False
        self.busy = True
        self.export_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.progress.configure(value=0)
        self.append_log("=" * 78)
        self.append_log("Exporting %d chapter(s): %s" % (len(chapters), ", ".join(c["package"] for c in chapters)))
        self.append_log("Options: textures=%s split=%s flythrough=%s collision=%s force=%s"
                        % (self.textures_var.get(), self.split_var.get(), self.fly_var.get(),
                           self.collision_var.get(), self.force_var.get()))
        self.append_log("Estimated total %s; free %s." % (human_gb(est), human_gb(free)))
        opts = {
            "textures": self.textures_var.get(),
            "split_by_layer": bool(self.split_var.get()),
            "flythrough": bool(self.fly_var.get()),
            "collision": bool(self.collision_var.get()),
            "force": bool(self.force_var.get()),
        }
        threading.Thread(target=self._export_worker, args=(chapters, opts), daemon=True).start()

    def _export_worker(self, chapters, opts):
        out_root = self.out_root()
        for idx, ch in enumerate(chapters, 1):
            if self.cancel:
                break
            self.q.put(("chapter_start", idx, len(chapters), ch["package"],
                        " / ".join(ch["titles"])))
            cmd = [sys.executable, str(HERE / "export_chapter.py"),
                   "--game", self.game_var.get().strip(),
                   "--chapter", ch["package"],
                   "--out", str(out_root / ch["package"]),
                   "--textures", opts["textures"],
                   "--cancel-file", str(CANCEL_FILE)]
            if opts["split_by_layer"]:
                cmd.append("--split-by-layer")
            if opts["flythrough"]:
                cmd.append("--flythrough")
            if opts["collision"]:
                cmd.append("--collision")
            if opts["force"]:
                cmd.append("--force")
            self.q.put(("log", "$ " + subprocess.list2cmdline(cmd)))
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            try:
                proc = subprocess.Popen(cmd, cwd=str(REPO), stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, bufsize=1,
                                        encoding="utf-8", errors="replace", creationflags=flags)
            except Exception as exc:
                self.q.put(("log", "ERROR starting export_chapter.py: %s" % exc))
                self.q.put(("error", "Could not start export_chapter.py: %s" % exc))
                return
            self.proc = proc
            for line in proc.stdout:
                line = line.rstrip()
                self.q.put(("log", line))
                m = re.match(r"\[(\d+)/(\d+)\]\s+(\S+)\s+(running|cached|disabled)", line)
                if m:
                    self.q.put(("step", int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)))
            rc = proc.wait()
            self.proc = None
            self.q.put(("chapter_done", ch["package"], rc))
            if self.cancel:
                break
        self.q.put(("run_done", self.cancel))

    def request_cancel(self):
        if not self.busy:
            return
        self.cancel = True
        self.cancel_btn.configure(state="disabled")
        try:
            CANCEL_FILE.parent.mkdir(parents=True, exist_ok=True)
            CANCEL_FILE.write_text("cancel\n", encoding="utf-8")
        except OSError:
            pass
        self.append_log("Cancel requested; the current step will finish, then the export stops.")
        self.status_text.set("Cancel requested — waiting for the current step…")

    # ---------------------------------------------------------------- poll
    def poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "scan":
                    _, i, n, pkg = msg
                    self.chapter_text.set("Scanning packages %d/%d: %s" % (i + 1, n, pkg))
                elif kind == "discovery":
                    _, build, doc = msg
                    self.on_discovery(build, doc)
                    self.chapter_text.set("No export running")
                elif kind == "chapter_start":
                    _, idx, total, pkg, title = msg
                    self.chapter_text.set("Chapter %d/%d: %s — %s" % (idx, total, pkg, title))
                    self.progress.configure(value=0)
                    self.step_text.set("starting…")
                elif kind == "step":
                    _, i, n, name, status = msg
                    self.progress.configure(maximum=n, value=i)
                    self.step_text.set("%s — %s" % (name, status))
                elif kind == "log":
                    self.append_log(msg[1])
                elif kind == "chapter_done":
                    _, pkg, rc = msg
                    ch = self.chapter_by_package(pkg)
                    if ch:
                        self._set_row(ch)
                    self.show_summary(pkg)
                    self.last_package = pkg
                    if rc == 0:
                        self.status_text.set("%s done." % pkg)
                    elif rc == 3:
                        self.status_text.set("%s cancelled after the current step." % pkg)
                    else:
                        self.status_text.set("%s failed (exit %d); see the log." % (pkg, rc))
                    self.update_estimate()
                elif kind == "run_done":
                    self.busy = False
                    self.cancel = False
                    self.proc = None
                    self.export_btn.configure(state="normal")
                    self.cancel_btn.configure(state="disabled")
                    self.chapter_text.set("No export running")
                    self.step_text.set("idle")
                    self.progress.configure(value=0)
                    try:
                        CANCEL_FILE.unlink()
                    except FileNotFoundError:
                        pass
                    self.refresh_status()
                    self.status_text.set("Export queue finished." if not msg[1] else "Export cancelled.")
                    if self.closing:
                        self.destroy()
                elif kind == "error":
                    self.busy = False
                    self.export_btn.configure(state="normal")
                    self.cancel_btn.configure(state="disabled")
                    self.chapter_text.set("No export running")
                    messagebox.showerror("Error", msg[1])
                    self.append_log("ERROR: " + msg[1])
                elif kind == "char_rows":
                    _, rows, doc = msg
                    self.on_char_rows(rows, doc)
                elif kind == "char_log":
                    self.append_log(msg[1])
                elif kind == "char_step":
                    _, i, n, name, status = msg
                    self.progress.configure(maximum=n, value=i)
                    self.step_text.set("%s — %s" % (name, status))
                elif kind == "char_batch":
                    _, i, n, cid = msg
                    self.progress.configure(maximum=n, value=i - 1)
                    self.char_status.set("Batch %d/%d: %s" % (i, n, cid))
                elif kind == "char_done":
                    _, rc, batch = msg
                    if rc == 0:
                        self.char_status.set("%s done." % (self.char_selected or "batch"))
                    elif rc == 3:
                        self.char_status.set("Cancelled; completed steps are reusable. "
                                             "Run again to resume.")
                    else:
                        self.char_status.set("Export failed (exit %d); see the log." % rc)
                        if not batch:
                            messagebox.showerror("Character export",
                                                 "export_character.py failed (exit %d).\n"
                                                 "See the log below." % rc)
                elif kind == "char_run_done":
                    _, rc, batch = msg
                    self.char_busy = False
                    self.char_cancel = False
                    self.char_proc = None
                    self.char_export_btn.configure(state="normal")
                    self.char_cancel_btn.configure(state="disabled")
                    self.progress.configure(value=0)
                    self.step_text.set("idle")
                    self.chapter_text.set("No export running")
                    try:
                        CHAR_CANCEL.unlink()
                    except FileNotFoundError:
                        pass
                    self.refresh_characters()
                    if self.closing:
                        self.destroy()
                elif kind == "char_error":
                    self.char_busy = False
                    self.char_export_btn.configure(state="normal")
                    self.char_cancel_btn.configure(state="disabled")
                    self.progress.configure(value=0)
                    self.step_text.set("idle")
                    messagebox.showerror("Characters", msg[1])
                    self.append_log("ERROR: " + msg[1])
        except queue.Empty:
            pass
        self.after(100, self.poll)

    # ---------------------------------------------------------------- open
    def open_output(self):
        pkgs = self.selected_packages()
        target = self.out_root() / pkgs[0] if len(pkgs) == 1 else self.out_root()
        if not target.is_dir():
            messagebox.showinfo("Output", "%s does not exist yet." % target)
            return
        try:
            os.startfile(str(target))
        except OSError as exc:
            messagebox.showerror("Open folder", str(exc))

    def open_report(self):
        pkgs = self.selected_packages()
        if len(pkgs) != 1:
            messagebox.showinfo("Report", "Select one chapter.")
            return
        p = self.out_root() / pkgs[0] / "report.md"
        if not p.is_file():
            messagebox.showinfo("Report", "%s does not exist yet." % p)
            return
        try:
            os.startfile(str(p))
        except OSError as exc:
            messagebox.showerror("Open report", str(exc))

    def _find_glb(self, package):
        d = self.out_root() / package
        info = d / "flythrough.json"
        if info.is_file():
            try:
                j = json.loads(info.read_text(encoding="utf-8"))
                if j.get("glb"):
                    return (d / j["glb"]).resolve(), bool(j.get("embedded"))
            except Exception:
                pass
        for name in (package + "_web.glb", package + ".glb"):
            p = d / "gltf" / name
            if p.is_file():
                return p.resolve(), name.endswith("_web.glb")
        return None, False

    def open_flythrough(self):
        pkgs = self.selected_packages()
        if len(pkgs) != 1:
            messagebox.showinfo("Fly-through", "Select one chapter.")
            return
        package = pkgs[0]
        glb, embedded = self._find_glb(package)
        if not glb:
            messagebox.showinfo("Fly-through", "Export %s (--flythrough or at least the glTF step) first." % package)
            return
        out = self.out_root()
        try:
            rel_out = out.relative_to(COMMAND_CONSOLE)
        except ValueError:
            messagebox.showerror(
                "Fly-through",
                "The output folder is outside %s, so the built-in local server cannot reach both "
                "the viewer and the glb. Use the default output folder or serve the two folders "
                "manually." % COMMAND_CONSOLE)
            return
        if self.server is None:
            handler = functools.partial(QuietHandler, directory=str(COMMAND_CONSOLE))
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            self.server_port = self.server.server_address[1]
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
            self.append_log("Local server: http://127.0.0.1:%d/ (root %s)" % (self.server_port, COMMAND_CONSOLE))
        rel_glb = glb.relative_to(COMMAND_CONSOLE).as_posix()
        q = {"glb": "/" + rel_glb}
        ch = self.chapter_by_package(package)
        if ch:
            q["title"] = "Chapter %s — %s" % ("/".join(map(str, ch["numbers"])),
                                              " / ".join(ch["titles"]))
        url = ("http://127.0.0.1:%d/%s/flythrough/chapter.html?%s"
               % (self.server_port, REPO.name, urllib.parse.urlencode(q)))
        if not embedded:
            self.append_log("WARNING: using the full glb (URI textures); the web glb is smaller. "
                            "Re-export with --flythrough for the embedded version.")
        self.append_log("Opening " + url)
        webbrowser.open(url)
        self.status_text.set("Fly-through opened in the browser.")

    # ---------------------------------------------------------------- close
    def on_close(self):
        if self.busy or self.char_busy:
            if not messagebox.askyesno("Export running",
                                       "Cancel after the current step and close the window?"):
                return
            self.closing = True
            if self.busy:
                self.request_cancel()
            if self.char_busy:
                self.request_char_cancel()
            self.status_text.set("Closing after the current step…")
            return
        self._shutdown()
        self.destroy()

    def _shutdown(self):
        if self.server is not None:
            try:
                self.server.shutdown()
                self.server.server_close()
            except Exception:
                pass
            self.server = None
        self._save_config()
        self._save_char_config()


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--demo", help="screenshot/testing: select this package and start an export after discovery")
    ap.add_argument("--demo-open", help="screenshot/testing: select this package and open the fly-through after discovery")
    ap.add_argument("--demo-force", action="store_true", help="with --demo, tick Force rebuild")
    ap.add_argument("--char-demo", help="screenshot/testing: select this character and start its export")
    ap.add_argument("--char-demo-open", help="screenshot/testing: select this character and open the viewer")
    ap.add_argument("--char-assembly", help="with --char-demo: select this recorded assembly")
    ap.add_argument("--char-demo-all", action="store_true",
                    help="screenshot/testing: run the filtered batch without the confirmation")
    ap.add_argument("--char-search", default=None,
                    help="screenshot/testing: set the character search filter")
    args = ap.parse_args()
    app = App(demo=args.demo, demo_force=args.demo_force, demo_open=args.demo_open,
              demo_char=args.char_demo, demo_char_open=args.char_demo_open,
              demo_char_assembly=args.char_assembly,
              demo_char_all=args.char_demo_all, demo_search=args.char_search)
    app.mainloop()


if __name__ == "__main__":
    main()
