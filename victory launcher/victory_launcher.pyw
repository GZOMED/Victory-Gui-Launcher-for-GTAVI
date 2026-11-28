"""
Victory Launcher - a small GUI for victory.exe (neon sunset theme)

Put this file next to victory.exe and double-click it (needs Python 3 with tkinter).
Options are checked against `victory play --help` at startup, so any switch your
build of victory.exe doesn't have is greyed out instead of causing an error.
"""
import json
import math
import os
import queue
import re
import shlex
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

IS_WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if IS_WIN else 0
NEW_CONSOLE = 0x00000010 if IS_WIN else 0

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(APP_DIR, "victory_launcher.json")

RES_CHOICES = ["default", "1440", "1080to1440", "4k"]
FRAMEGEN_CHOICES = ["off", "2", "3", "4", "5", "6"]
FGTYPE_CHOICES = ["auto", "dlss", "fsr"]

# palette
C_DEEP = "#0b0319"
C_PANEL = "#140828"
C_FIELD = "#1f0f40"
C_EDGE = "#5b1a7a"
C_PINK = "#ff2d7a"
C_ORANGE = "#ff7a3c"
C_YELLOW = "#ffc23d"
C_CYAN = "#3df5ff"
C_TEXT = "#ffe9f3"
C_DIM = "#7a6a9a"
C_HINT = "#9a86c9"

SKY_STOPS = [(0.0, "#12062e"), (0.5, "#5b1a7a"), (0.78, "#ff2d7a"), (0.93, "#ff7a3c"), (1.0, "#ffc23d")]


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp_color(c1, c2, t):
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def sky_color(t):
    t = max(0.0, min(1.0, t))
    for (t0, c0), (t1, c1) in zip(SKY_STOPS, SKY_STOPS[1:]):
        if t <= t1:
            return lerp_color(c0, c1, (t - t0) / (t1 - t0))
    return SKY_STOPS[-1][1]


def parse_flags(text):
    return set(re.findall(r"--[a-z0-9][a-z0-9-]*", text))


def parse_commands(text):
    cmds, on = [], False
    for line in text.splitlines():
        if re.match(r"^(Commands|Subcommands):", line.strip()):
            on = True
            continue
        if on:
            if not line.strip():
                break
            m = re.match(r"^\s{2}([a-z0-9][\w-]*)(?:\s{2,}.*)?$", line)
            if m and m.group(1) != "help":
                cmds.append(m.group(1))
    return cmds


class Launcher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Victory Launcher")
        self.geometry("800x830")
        self.minsize(720, 720)
        self.configure(bg=C_DEEP)

        self.proc = None
        self.q = queue.Queue()
        self.play_help = ""
        self.flags = set()
        self.glow_items = []
        self.glow_phase = 0.0
        self._hdr_w = 0

        s = self.load_settings()
        self.v_victory = tk.StringVar(value=self.find_victory(s.get("victory", "")))
        self.v_game = tk.StringVar(value=s.get("game", ""))
        self.v_series = tk.BooleanVar(value=s.get("series_s", False))
        self.v_res = tk.StringVar(value=s.get("res", "default"))
        self.v_dlss = tk.BooleanVar(value=s.get("dlss", False))
        self.v_fg = tk.StringVar(value=s.get("framegen", "off"))
        self.v_fgready = tk.BooleanVar(value=s.get("fg_ready", False))
        self.v_fgtype = tk.StringVar(value=s.get("fg_type", "auto"))
        self.v_fps = tk.StringVar(value=s.get("fps", ""))
        self.v_preload = tk.BooleanVar(value=s.get("preload", False))
        self.v_console = tk.BooleanVar(value=s.get("console", False))
        self.v_extra = tk.StringVar(value=s.get("extra", ""))
        self.v_cmd = tk.StringVar()
        self.v_cmdargs = tk.StringVar()

        self.setup_style()
        self.build_ui()
        self.txt_sets.insert("1.0", s.get("sets", ""))
        for v in (self.v_victory, self.v_game, self.v_series, self.v_res, self.v_dlss, self.v_fg,
                  self.v_fgready, self.v_fgtype, self.v_fps, self.v_preload, self.v_extra):
            v.trace_add("write", lambda *_: self.update_preview())
        self.txt_sets.bind("<KeyRelease>", lambda e: self.update_preview())

        self.refresh_caps()
        self.after(100, self.poll)
        self.after(90, self.animate)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------- settings ----------
    def find_victory(self, saved):
        if saved and os.path.isfile(saved):
            return saved
        for d in (APP_DIR, os.getcwd(), os.path.dirname(APP_DIR)):
            p = os.path.join(d, "victory.exe")
            if os.path.isfile(p):
                return p
        return saved or ""

    def load_settings(self):
        try:
            with open(SETTINGS, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def save_settings(self):
        data = {
            "victory": self.v_victory.get(), "game": self.v_game.get(),
            "series_s": self.v_series.get(), "res": self.v_res.get(), "dlss": self.v_dlss.get(),
            "framegen": self.v_fg.get(), "fg_ready": self.v_fgready.get(), "fg_type": self.v_fgtype.get(),
            "fps": self.v_fps.get(), "preload": self.v_preload.get(), "console": self.v_console.get(),
            "extra": self.v_extra.get(), "sets": self.txt_sets.get("1.0", "end").strip(),
        }
        try:
            with open(SETTINGS, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    # ---------- theme ----------
    def setup_style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        base = ("Segoe UI", 10)
        st.configure(".", background=C_DEEP, foreground=C_TEXT, fieldbackground=C_FIELD, bordercolor=C_EDGE,
                     lightcolor=C_DEEP, darkcolor=C_DEEP, troughcolor=C_FIELD, focuscolor=C_DEEP, font=base)
        st.configure("TFrame", background=C_DEEP)
        st.configure("TLabel", background=C_DEEP, foreground=C_TEXT)
        st.configure("Hint.TLabel", foreground=C_HINT, font=("Segoe UI", 9))
        st.configure("Warn.TLabel", foreground=C_YELLOW, font=("Segoe UI", 9, "bold"))
        st.configure("Cmd.TLabel", foreground=C_CYAN, font=("Consolas", 9))
        st.configure("TLabelframe", background=C_DEEP, bordercolor=C_PINK, lightcolor=C_PINK, darkcolor=C_PINK,
                     relief="solid", borderwidth=1)
        st.configure("TLabelframe.Label", background=C_DEEP, foreground=C_CYAN, font=("Segoe UI", 9, "bold"))

        st.configure("TEntry", fieldbackground=C_FIELD, foreground="white", insertcolor="white",
                     bordercolor=C_EDGE, lightcolor=C_FIELD, darkcolor=C_FIELD, padding=5)
        st.map("TEntry", bordercolor=[("focus", C_PINK)], fieldbackground=[("disabled", "#17092f")],
               foreground=[("disabled", C_DIM)])

        st.configure("TCombobox", fieldbackground=C_FIELD, background=C_FIELD, foreground="white",
                     arrowcolor=C_PINK, bordercolor=C_EDGE, lightcolor=C_FIELD, darkcolor=C_FIELD, padding=5,
                     selectbackground=C_FIELD, selectforeground="white")
        st.map("TCombobox",
               fieldbackground=[("readonly", C_FIELD), ("disabled", "#17092f")],
               foreground=[("readonly", "white"), ("disabled", C_DIM)],
               selectbackground=[("readonly", C_FIELD)], selectforeground=[("readonly", "white")],
               arrowcolor=[("disabled", C_DIM)], bordercolor=[("focus", C_PINK)],
               background=[("active", C_FIELD), ("readonly", C_FIELD)])
        self.option_add("*TCombobox*Listbox.background", C_FIELD)
        self.option_add("*TCombobox*Listbox.foreground", "white")
        self.option_add("*TCombobox*Listbox.selectBackground", C_PINK)
        self.option_add("*TCombobox*Listbox.selectForeground", "white")
        self.option_add("*TCombobox*Listbox.font", base)

        st.configure("TCheckbutton", background=C_DEEP, foreground=C_TEXT, indicatorbackground=C_FIELD,
                     indicatorforeground="white", indicatorcolor=C_FIELD, bordercolor=C_EDGE,
                     lightcolor=C_FIELD, darkcolor=C_FIELD, indicatorrelief="flat", padding=3)
        st.map("TCheckbutton",
               background=[("active", C_DEEP)],
               foreground=[("disabled", C_DIM), ("active", C_YELLOW)],
               indicatorcolor=[("selected", C_PINK), ("disabled", "#17092f")],
               bordercolor=[("active", C_PINK)])

        st.configure("Vertical.TScrollbar", background=C_EDGE, troughcolor=C_DEEP, bordercolor=C_DEEP,
                     arrowcolor=C_TEXT, lightcolor=C_EDGE, darkcolor=C_EDGE)
        st.map("Vertical.TScrollbar", background=[("active", C_PINK)])

    def make_button(self, parent, text, cmd, primary=False, big=False):
        bg = C_PINK if primary else C_FIELD
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg="white", bd=0, relief="flat",
                      activebackground=C_ORANGE, activeforeground="white", disabledforeground=C_DIM,
                      font=("Segoe UI", 11 if big else 10, "bold"), padx=22 if big else 14,
                      pady=8 if big else 5, cursor="hand2", highlightthickness=0)
        b._base = bg

        def enter(_):
            if str(b["state"]) == "normal":
                b.configure(bg=C_ORANGE if primary else C_EDGE)

        b.bind("<Enter>", enter)
        b.bind("<Leave>", lambda e: b.configure(bg=b._base))
        return b

    # ---------- header art ----------
    def draw_header(self, w):
        c = self.header
        c.delete("all")
        h = 100
        self.glow_items = []
        for y in range(0, h, 2):
            c.create_rectangle(0, y, w, y + 2, fill=sky_color(y / h), outline="")
        # a few stars
        for sx, sy in ((40, 12), (130, 30), (260, 10), (330, 40), (470, 16), (560, 34), (80, 52)):
            if sx < w:
                c.create_oval(sx, sy, sx + 2, sy + 2, fill="#e9d8ff", outline="")
        # sun at the right, sitting on the horizon
        cx, cy, r = w - 130, h, 78
        c.create_oval(cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10,
                      fill=lerp_color(sky_color(0.9), C_YELLOW, 0.25), outline="")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#ffb347", outline="")
        c.create_oval(cx - r + 14, cy - r + 8, cx + r - 14, cy + r - 40, fill="#ffd36a", outline="")
        y, bh = cy - 52, 3
        while y < h:
            half = math.sqrt(max(r * r - (y - cy) ** 2, 0))
            c.create_rectangle(cx - half - 1, y, cx + half + 1, y + bh, fill=sky_color(y / h), outline="")
            y += bh + 7
            bh += 1
        # ground strip
        c.create_rectangle(0, h - 8, w, h, fill=C_DEEP, outline="")
        c.create_line(0, h - 8, w, h - 8, fill=C_PINK, width=2)
        # palms
        self.palm(c, w - 40, h + 4, 70, -10)
        self.palm(c, w - 235, h + 4, 55, 8)
        # title
        font = ("Segoe UI Black", 34, "italic")
        c.create_text(25, 13, text="VICTORY", font=font, fill="#2a0a4a", anchor="nw")
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            self.glow_items.append(c.create_text(20 + dx, 8 + dy, text="VICTORY", font=font, fill=C_PINK, anchor="nw"))
        c.create_text(20, 8, text="VICTORY", font=font, fill=C_TEXT, anchor="nw")
        c.create_text(24, 68, text="L A U N C H E R", font=("Segoe UI", 9, "bold"), fill=C_CYAN, anchor="nw")

    @staticmethod
    def palm(c, x, base, h, lean):
        col = C_DEEP
        top = (x + lean, base - h)
        mid = (x + lean * 0.2, base - h * 0.5)
        c.create_line(x, base, mid[0], mid[1], top[0], top[1], smooth=True, width=5, fill=col, capstyle="round")
        for ang in (10, 40, 75, 105, 140, 170):
            a = math.radians(ang)
            ln = 38 + 8 * math.sin(a)
            ctrl = (top[0] + 0.6 * ln * math.cos(a), top[1] - 0.6 * ln * math.sin(a) - 4)
            end = (top[0] + ln * math.cos(a), top[1] - ln * math.sin(a) * 0.3 + 22)
            c.create_line(top[0], top[1], ctrl[0], ctrl[1], end[0], end[1], smooth=True, width=3,
                          fill=col, capstyle="round")

    def on_header_resize(self, e):
        if abs(e.width - self._hdr_w) > 2:
            self._hdr_w = e.width
            self.draw_header(e.width)

    def animate(self):
        self.glow_phase += 0.07
        col = lerp_color(C_PINK, C_ORANGE, (math.sin(self.glow_phase) + 1) / 2)
        for item in self.glow_items:
            self.header.itemconfigure(item, fill=col)
        self.after(90, self.animate)

    # ---------- UI ----------
    def build_ui(self):
        pad = {"padx": 8, "pady": 4}

        self.header = tk.Canvas(self, height=100, highlightthickness=0, bg=C_DEEP)
        self.header.pack(fill="x")
        self.header.bind("<Configure>", self.on_header_resize)

        root = ttk.Frame(self, padding=(14, 10, 14, 12))
        root.pack(fill="both", expand=True)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(4, weight=1)

        # Files
        paths = ttk.LabelFrame(root, text=" FILES ")
        paths.grid(row=0, column=0, sticky="ew")
        paths.columnconfigure(1, weight=1)
        ttk.Label(paths, text="victory.exe").grid(row=0, column=0, sticky="w", **pad)
        e1 = ttk.Entry(paths, textvariable=self.v_victory)
        e1.grid(row=0, column=1, sticky="ew", **pad)
        e1.bind("<FocusOut>", lambda e: self.refresh_caps())
        e1.bind("<Return>", lambda e: self.refresh_caps())
        self.make_button(paths, "Browse", self.pick_victory).grid(row=0, column=2, **pad)
        ttk.Label(paths, text="Game .exe").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(paths, textvariable=self.v_game).grid(row=1, column=1, sticky="ew", **pad)
        self.make_button(paths, "Browse", self.pick_game).grid(row=1, column=2, **pad)
        self.lbl_files = ttk.Label(paths, text="", style="Hint.TLabel")
        self.lbl_files.grid(row=2, column=0, columnspan=3, sticky="w", padx=8, pady=(0, 6))

        # Options
        opt = ttk.LabelFrame(root, text=" PLAY OPTIONS ")
        opt.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        opt.columnconfigure(1, weight=1)
        opt.columnconfigure(3, weight=1)

        self.w = {}
        self.w["series"] = ttk.Checkbutton(opt, text="Series S profile (720p internal)", variable=self.v_series)
        self.w["series"].grid(row=0, column=0, columnspan=2, sticky="w", **pad)
        self.w["dlss"] = ttk.Checkbutton(opt, text="Use DLSS upscaling", variable=self.v_dlss)
        self.w["dlss"].grid(row=0, column=2, columnspan=2, sticky="w", **pad)

        ttk.Label(opt, text="Resolution").grid(row=1, column=0, sticky="w", **pad)
        self.w["res"] = ttk.Combobox(opt, textvariable=self.v_res, values=RES_CHOICES, state="readonly", width=14)
        self.w["res"].grid(row=1, column=1, sticky="w", **pad)
        ttk.Label(opt, text="FPS cap").grid(row=1, column=2, sticky="w", **pad)
        self.w["fps"] = ttk.Entry(opt, textvariable=self.v_fps, width=8)
        self.w["fps"].grid(row=1, column=3, sticky="w", **pad)

        ttk.Label(opt, text="Frame generation").grid(row=2, column=0, sticky="w", **pad)
        self.w["fg"] = ttk.Combobox(opt, textvariable=self.v_fg, values=FRAMEGEN_CHOICES, state="readonly", width=14)
        self.w["fg"].grid(row=2, column=1, sticky="w", **pad)
        ttk.Label(opt, text="FG type").grid(row=2, column=2, sticky="w", **pad)
        self.w["fgtype"] = ttk.Combobox(opt, textvariable=self.v_fgtype, values=FGTYPE_CHOICES, state="readonly", width=8)
        self.w["fgtype"].grid(row=2, column=3, sticky="w", **pad)

        self.w["fgready"] = ttk.Checkbutton(opt, text="Frame gen ready-but-off (switch it on with F1 in game)",
                                            variable=self.v_fgready)
        self.w["fgready"].grid(row=3, column=0, columnspan=4, sticky="w", **pad)
        self.w["preload"] = ttk.Checkbutton(opt, text="Preload shaders before starting (can take a while)",
                                            variable=self.v_preload)
        self.w["preload"].grid(row=4, column=0, columnspan=4, sticky="w", **pad)
        ttk.Checkbutton(opt, text="Show a separate console window instead of the log below",
                        variable=self.v_console).grid(row=5, column=0, columnspan=4, sticky="w", **pad)

        # Advanced
        adv = ttk.LabelFrame(root, text=" ADVANCED ")
        adv.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        adv.columnconfigure(1, weight=1)
        ttk.Label(adv, text="--set NAME=VALUE\n(one per line)").grid(row=0, column=0, sticky="nw", **pad)
        self.txt_sets = tk.Text(adv, height=3, width=40, font=("Consolas", 10), bg=C_FIELD, fg="white",
                                insertbackground="white", relief="flat", highlightthickness=1,
                                highlightbackground=C_EDGE, highlightcolor=C_PINK, padx=6, pady=4)
        self.txt_sets.grid(row=0, column=1, sticky="ew", **pad)
        ttk.Label(adv, text="Extra args").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(adv, textvariable=self.v_extra).grid(row=1, column=1, sticky="ew", **pad)

        # Preview
        self.preview = ttk.Label(root, text="", style="Cmd.TLabel", wraplength=740, justify="left")
        self.preview.grid(row=3, column=0, sticky="ew", pady=(10, 0))

        # Buttons + log
        mid = ttk.Frame(root)
        mid.grid(row=4, column=0, sticky="nsew", pady=(8, 0))
        mid.columnconfigure(0, weight=1)
        mid.rowconfigure(1, weight=1)

        bar = ttk.Frame(mid)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.btn_play = self.make_button(bar, "▶  PLAY", self.on_play, primary=True, big=True)
        self.btn_play.pack(side="left", padx=(0, 8))
        self.btn_preload = self.make_button(bar, "Preload shaders", lambda: self.run_cmd(["preload"]))
        self.btn_preload.pack(side="left", padx=(0, 8))
        self.btn_stop = self.make_button(bar, "Stop", self.on_stop)
        self.btn_stop.configure(state="disabled")
        self.btn_stop.pack(side="left", padx=(0, 8))
        self.make_button(bar, "Help", lambda: self.run_cmd(["--help"])).pack(side="left", padx=(0, 8))
        self.make_button(bar, "Clear log", self.clear_log).pack(side="right")

        self.log = tk.Text(mid, height=9, state="disabled", wrap="word", font=("Consolas", 9),
                           bg="#07010f", fg="#d7ccff", relief="flat", highlightthickness=1,
                           highlightbackground=C_EDGE, padx=8, pady=6)
        self.log.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        self.log.tag_configure("cmd", foreground=C_YELLOW)
        self.log.tag_configure("sys", foreground=C_PINK)
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.log.yview)
        sb.grid(row=1, column=1, sticky="ns", pady=(8, 0))
        self.log.configure(yscrollcommand=sb.set)

        # Other commands
        oth = ttk.LabelFrame(root, text=" OTHER COMMANDS · fetch DLSS/FSR files, inspect … ")
        oth.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        oth.columnconfigure(2, weight=1)
        self.cb_cmd = ttk.Combobox(oth, textvariable=self.v_cmd, values=[], width=18)
        self.cb_cmd.grid(row=0, column=0, **pad)
        self.make_button(oth, "Run", self.on_run_other, primary=True).grid(row=0, column=1, **pad)
        ttk.Entry(oth, textvariable=self.v_cmdargs).grid(row=0, column=2, sticky="ew", **pad)
        self.make_button(oth, "Command help", self.on_cmd_help).grid(row=0, column=3, **pad)

    # ---------- file pickers ----------
    def pick_victory(self):
        p = filedialog.askopenfilename(title="Select victory.exe", filetypes=[("Executable", "*.exe"), ("All", "*.*")])
        if p:
            self.v_victory.set(os.path.normpath(p))
            self.refresh_caps()

    def pick_game(self):
        p = filedialog.askopenfilename(title="Select the game executable", filetypes=[("Executable", "*.exe"), ("All", "*.*")])
        if p:
            self.v_game.set(os.path.normpath(p))

    # ---------- capabilities ----------
    def capture(self, args):
        exe = self.v_victory.get().strip()
        if not os.path.isfile(exe):
            return ""
        try:
            r = subprocess.run([exe] + args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=20, creationflags=NO_WINDOW, cwd=os.path.dirname(exe))
            return (r.stdout or "") + (r.stderr or "")
        except Exception as e:
            return f"[error: {e}]"

    def refresh_caps(self):
        top = self.capture(["--help"])
        self.play_help = self.capture(["play", "--help"])
        self.flags = parse_flags(self.play_help)
        self.cb_cmd["values"] = parse_commands(top)
        if not self.v_cmd.get() and self.cb_cmd["values"]:
            self.v_cmd.set(self.cb_cmd["values"][0])

        known = bool(self.flags)

        def toggle(widget, *flags):
            ok = (not known) or any(f in self.flags for f in flags)
            widget.configure(state=("normal" if ok else "disabled"))

        toggle(self.w["series"], "--series-s", "--series")
        toggle(self.w["dlss"], "--dlss")
        for key, flag in (("res", "--res"), ("fg", "--framegen"), ("fgtype", "--fg-type")):
            ok = (not known) or flag in self.flags
            self.w[key].configure(state=("readonly" if ok else "disabled"))
        toggle(self.w["fps"], "--fps")
        toggle(self.w["fgready"], "--framegen-ready", "--no-framegen-ready")
        toggle(self.w["preload"], "--preload")

        exe = self.v_victory.get().strip()
        if not os.path.isfile(exe):
            self.lbl_files.configure(text="⚠ victory.exe not found: click Browse and select it.", style="Warn.TLabel")
        else:
            beside = os.path.join(os.path.dirname(exe), "game_scarlett_master.exe")
            if os.path.isfile(beside):
                msg = "✓ game_scarlett_master.exe found beside victory.exe (leave Game .exe empty)"
            else:
                msg = "(empty = game_scarlett_master.exe beside victory.exe)"
            self.lbl_files.configure(text=msg, style="Hint.TLabel")
        self.update_preview()

    def has(self, flag):
        return (not self.flags) or flag in self.flags

    def takes_value(self, flag):
        return bool(re.search(re.escape(flag) + r"[ =]<", self.play_help))

    # ---------- command building ----------
    def play_args(self):
        a = ["play"]
        if self.v_game.get().strip() and self.has("--exe"):
            a += ["--exe", self.v_game.get().strip()]
        if self.v_series.get():
            if "--series-s" in self.flags:
                a += ["--series-s"]
            elif "--series" in self.flags:
                a += ["--series"] + (["s"] if self.takes_value("--series") else [])
            elif not self.flags:
                a += ["--series-s"]
        if self.v_res.get() != "default" and self.has("--res"):
            a += ["--res", self.v_res.get()]
        if self.v_dlss.get() and self.has("--dlss"):
            a += ["--dlss"]
        if self.v_fg.get() != "off" and self.has("--framegen"):
            a += ["--framegen", self.v_fg.get()]
        if self.v_fgready.get() and self.has("--framegen-ready"):
            a += ["--framegen-ready"]
        if self.v_fgtype.get() != "auto" and self.has("--fg-type"):
            a += ["--fg-type", self.v_fgtype.get()]
        if self.v_fps.get().strip() and self.has("--fps"):
            a += ["--fps", self.v_fps.get().strip()]
        if self.v_preload.get() and self.has("--preload"):
            a += ["--preload"]
        for line in self.txt_sets.get("1.0", "end").splitlines():
            line = line.strip()
            if line and "=" in line:
                a += ["--set", line]
        extra = self.v_extra.get().strip()
        if extra:
            a += self.split_args(extra)
        return a

    @staticmethod
    def split_args(s):
        try:
            if IS_WIN:
                return [x.strip('"') for x in shlex.split(s, posix=False)]
            return shlex.split(s)
        except ValueError:
            return s.split()

    def update_preview(self):
        exe = os.path.basename(self.v_victory.get().strip() or "victory.exe")
        parts = [exe] + self.play_args()
        self.preview.configure(text="> " + " ".join(f'"{p}"' if " " in p else p for p in parts))

    # ---------- running ----------
    def log_write(self, text, tag=None):
        self.log.configure(state="normal")
        self.log.insert("end", text, tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def on_play(self):
        self.save_settings()
        self.run_cmd(self.play_args())

    def on_run_other(self):
        cmd = self.v_cmd.get().strip()
        if not cmd:
            return
        self.run_cmd([cmd] + self.split_args(self.v_cmdargs.get()))

    def on_cmd_help(self):
        cmd = self.v_cmd.get().strip()
        self.run_cmd(([cmd] if cmd else []) + ["--help"])

    def run_cmd(self, args):
        if self.proc and self.proc.poll() is None:
            messagebox.showinfo("Victory Launcher", "A command is already running. Stop it first.")
            return
        exe = self.v_victory.get().strip()
        if not os.path.isfile(exe):
            messagebox.showerror("Victory Launcher", "victory.exe not found. Select it under Files.")
            return
        cmdline = [exe] + args
        self.log_write("\n> " + " ".join(f'"{p}"' if " " in p else p for p in cmdline) + "\n", "cmd")
        try:
            if self.v_console.get() and IS_WIN:
                self.proc = subprocess.Popen(cmdline, cwd=os.path.dirname(exe), creationflags=NEW_CONSOLE)
            else:
                self.proc = subprocess.Popen(cmdline, cwd=os.path.dirname(exe), stdout=subprocess.PIPE,
                                             stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                                             text=True, encoding="utf-8", errors="replace", bufsize=1)
                threading.Thread(target=self.reader, args=(self.proc,), daemon=True).start()
        except Exception as e:
            self.log_write(f"[could not start: {e}]\n", "sys")
            return
        self.set_running(True)

    def reader(self, proc):
        for line in proc.stdout:
            self.q.put(line)
        proc.wait()
        self.q.put(None)

    def poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item is None:
                    self.log_write(f"[exited with code {self.proc.returncode if self.proc else '?'}]\n", "sys")
                    self.set_running(False)
                else:
                    self.log_write(item)
        except queue.Empty:
            pass
        # separate-console mode has no reader thread
        if self.proc and self.proc.stdout is None and self.proc.poll() is not None:
            self.log_write(f"[exited with code {self.proc.returncode}]\n", "sys")
            self.proc = None
            self.set_running(False)
        self.after(100, self.poll)

    def set_running(self, running):
        st = "disabled" if running else "normal"
        self.btn_play.configure(state=st, bg=(C_FIELD if running else C_PINK))
        self.btn_play._base = C_FIELD if running else C_PINK
        self.btn_preload.configure(state=st)
        self.btn_stop.configure(state="normal" if running else "disabled")

    def on_stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                if IS_WIN:
                    subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                                   creationflags=NO_WINDOW, capture_output=True)
                else:
                    self.proc.terminate()
            except Exception as e:
                self.log_write(f"[stop failed: {e}]\n", "sys")

    def on_close(self):
        self.save_settings()
        if self.proc and self.proc.poll() is None:
            if not messagebox.askyesno("Victory Launcher", "Something is still running. Stop it and quit?"):
                return
            self.on_stop()
        self.destroy()


if __name__ == "__main__":
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    Launcher().mainloop()
