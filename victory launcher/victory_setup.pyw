"""
Victory Launcher Setup - neon sunset themed installer

Build with build_installer.bat (creates VictorySetup.exe with the launcher bundled inside).
Style is an original sunset / palm-tree / synthwave look.
"""
import math
import os
import queue
import random
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

try:
    import winreg
except ImportError:  # not on Windows
    winreg = None

IS_WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if IS_WIN else 0
APP_NAME = "Victory Launcher"
LAUNCHER_EXE = "VictoryLauncher.exe"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\VictoryLauncher"

W, H = 920, 580
HORIZON = 400

# palette
C_DEEP = "#0b0319"
C_CARD = "#140828"
C_FIELD = "#1f0f40"
C_PINK = "#ff2d7a"
C_ORANGE = "#ff7a3c"
C_YELLOW = "#ffc23d"
C_CYAN = "#3df5ff"
C_TEXT = "#ffe9f3"
C_BODY = "#cdb8ff"

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))


def resource_path(rel):
    base = getattr(sys, "_MEIPASS", APP_DIR)
    return os.path.join(base, rel)


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp_color(c1, c2, t):
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


SKY_STOPS = [(0.0, "#12062e"), (0.45, "#5b1a7a"), (0.72, "#ff2d7a"), (0.9, "#ff7a3c"), (1.0, "#ffc23d")]


def sky_color(y):
    t = max(0.0, min(1.0, y / HORIZON))
    for (t0, c0), (t1, c1) in zip(SKY_STOPS, SKY_STOPS[1:]):
        if t <= t1:
            return lerp_color(c0, c1, (t - t0) / (t1 - t0))
    return SKY_STOPS[-1][1]


class Setup(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} Setup")
        self.resizable(False, False)
        x = (self.winfo_screenwidth() - W) // 2
        y = (self.winfo_screenheight() - H) // 2
        self.geometry(f"{W}x{H}+{max(x, 0)}+{max(y, 40)}")
        self.configure(bg=C_DEEP)

        # state
        beside = os.path.join(APP_DIR, "victory.exe")
        default_dir = APP_DIR if os.path.isfile(beside) else os.path.join(
            os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Programs", "Victory Launcher")
        self.v_dir = tk.StringVar(value=default_dir)
        self.v_src = tk.StringVar(value=beside if os.path.isfile(beside) else "")
        self.v_desktop = tk.BooleanVar(value=True)
        self.v_start = tk.BooleanVar(value=True)
        self.v_launch = tk.BooleanVar(value=True)
        self.q = queue.Queue()
        self.page = 0
        self.installing = False
        self.dest_final = default_dir
        self.glow_phase = 0.0

        self.canvas = tk.Canvas(self, width=W, height=H, highlightthickness=0, bg=C_DEEP)
        self.canvas.pack()
        self.draw_art()

        self.card = tk.Frame(self.canvas, bg=C_CARD, highlightthickness=2, highlightbackground=C_PINK)
        self.canvas.create_window(36, 180, anchor="nw", window=self.card, width=540, height=362)
        self.step_lbl = tk.Label(self.card, bg=C_CARD, fg=C_CYAN, font=("Segoe UI", 9, "bold"), anchor="w")
        self.step_lbl.pack(fill="x", padx=22, pady=(14, 0))
        self.content = tk.Frame(self.card, bg=C_CARD)
        self.content.pack(fill="both", expand=True, padx=22, pady=(4, 0))
        self.bar = tk.Frame(self.card, bg=C_CARD)
        self.bar.pack(fill="x", padx=22, pady=(0, 16))
        self.btn_cancel = self.make_button(self.bar, "CANCEL", self.on_cancel, primary=False)
        self.btn_cancel.pack(side="left")
        self.btn_next = self.make_button(self.bar, "NEXT  ▸", self.on_next)
        self.btn_next.pack(side="right")
        self.btn_back = self.make_button(self.bar, "◂  BACK", self.on_back, primary=False)
        self.btn_back.pack(side="right", padx=(0, 10))

        self.show_page(0)
        self.after(60, self.poll)
        self.after(80, self.animate)
        self.protocol("WM_DELETE_WINDOW", self.on_cancel)

    # ------------------------------------------------------------------ art
    def draw_art(self):
        c = self.canvas
        rnd = random.Random(7)

        # sky gradient
        step = 3
        for y in range(0, HORIZON + step, step):
            c.create_rectangle(0, y, W, y + step, fill=sky_color(y), outline="")

        # stars
        for _ in range(70):
            sx, sy = rnd.randint(0, W), rnd.randint(0, 250)
            s = rnd.choice((1, 1, 2))
            col = lerp_color("#ffffff", "#c9a8ff", rnd.random())
            c.create_oval(sx, sy, sx + s, sy + s, fill=col, outline="")

        # sun
        cx, cy, r = 740, 335, 125
        c.create_oval(cx - r - 14, cy - r - 14, cx + r + 14, cy + r + 14, fill=lerp_color(sky_color(cy), C_YELLOW, 0.25), outline="")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#ffb347", outline="")
        c.create_oval(cx - r + 18, cy - r + 10, cx + r - 18, cy + r - 40, fill="#ffd36a", outline="")
        # stripes cut out of the sun's lower half
        y = cy + 15
        h = 3
        while y < HORIZON:
            half = math.sqrt(max(r * r - (y - cy) ** 2, 0))
            c.create_rectangle(cx - half - 1, y, cx + half + 1, y + h, fill=sky_color(y), outline="")
            y += h + 9
            h += 1

        # ground + perspective grid
        c.create_rectangle(0, HORIZON, W, H, fill=C_DEEP, outline="")
        vpx = cx
        for gx in range(-1400, W + 1400, 90):
            c.create_line(gx, H, vpx + (gx - vpx) * 0.04, HORIZON, fill="#4a1670")
        for i in range(1, 10):
            gy = HORIZON + (H - HORIZON) * (i / 9) ** 2
            c.create_line(0, gy, W, gy, fill="#4a1670")
        c.create_line(0, HORIZON, W, HORIZON, fill=C_PINK, width=2)

        # palms
        self.palm(655, H + 10, 300, -40)
        self.palm(820, H + 10, 360, 45)
        self.palm(905, H + 10, 250, -25)

        # title
        self.glow_items = []
        self.neon_text(46, 28, "VICTORY", ("Segoe UI Black", 54, "italic"))
        c.create_text(52, 126, text="L A U N C H E R    S E T U P", fill=C_CYAN,
                      font=("Segoe UI", 12, "bold"), anchor="nw")
        c.create_text(W - 16, H - 12, text="SUNSET EDITION  ·  v1.0", fill=C_BODY,
                      font=("Segoe UI", 8), anchor="se")

    def neon_text(self, x, y, text, font):
        c = self.canvas
        c.create_text(x + 5, y + 6, text=text, font=font, fill="#2a0a4a", anchor="nw")
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, 2), (-2, 2), (2, -2)):
            self.glow_items.append(c.create_text(x + dx, y + dy, text=text, font=font, fill=C_PINK, anchor="nw"))
        c.create_text(x, y, text=text, font=font, fill=C_TEXT, anchor="nw")

    def palm(self, x, base, h, lean):
        c = self.canvas
        col = "#0b0319"
        top = (x + lean, base - h)
        mid = (x + lean * 0.15, base - h * 0.5)
        c.create_line(x, base, mid[0], mid[1], top[0], top[1], smooth=True, width=10, fill=col, capstyle="round")
        for ang in (8, 32, 58, 88, 122, 150, 174):
            a = math.radians(ang)
            length = 95 + 18 * math.sin(ang)
            ctrl = (top[0] + 0.6 * length * math.cos(a), top[1] - 0.6 * length * math.sin(a) - 10)
            end = (top[0] + length * math.cos(a), top[1] - length * math.sin(a) * 0.3 + 55)
            c.create_line(top[0], top[1], ctrl[0], ctrl[1], end[0], end[1], smooth=True, width=6,
                          fill=col, capstyle="round")
            c.create_line(top[0], top[1] + 3, ctrl[0], ctrl[1] + 12, end[0], end[1] + 8, smooth=True, width=3,
                          fill=col, capstyle="round")

    def animate(self):
        self.glow_phase += 0.07
        t = (math.sin(self.glow_phase) + 1) / 2
        col = lerp_color(C_PINK, C_ORANGE, t)
        for item in self.glow_items:
            self.canvas.itemconfigure(item, fill=col)
        self.after(80, self.animate)

    # ------------------------------------------------------------ widgets
    def make_button(self, parent, text, cmd, primary=True):
        bg = C_PINK if primary else C_FIELD
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg="white", bd=0, relief="flat",
                      activebackground=C_ORANGE, activeforeground="white", disabledforeground="#7a6a9a",
                      font=("Segoe UI", 10, "bold"), padx=20, pady=7, cursor="hand2")
        b.bind("<Enter>", lambda e: b.configure(bg=C_ORANGE) if str(b["state"]) == "normal" else None)
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        return b

    def heading(self, text):
        tk.Label(self.content, text=text, bg=C_CARD, fg=C_TEXT, font=("Segoe UI Black", 17, "italic"),
                 justify="left", anchor="w").pack(fill="x", pady=(2, 8))

    def body(self, text, **kw):
        lbl = tk.Label(self.content, text=text, bg=C_CARD, fg=C_BODY, font=("Segoe UI", 10),
                       justify="left", anchor="w", wraplength=490, **kw)
        lbl.pack(fill="x", pady=(0, 6))
        return lbl

    def field_row(self, label, var, browse_cmd):
        tk.Label(self.content, text=label, bg=C_CARD, fg=C_CYAN, font=("Segoe UI", 9, "bold"),
                 anchor="w").pack(fill="x", pady=(6, 2))
        row = tk.Frame(self.content, bg=C_CARD)
        row.pack(fill="x")
        e = tk.Entry(row, textvariable=var, bg=C_FIELD, fg="white", insertbackground="white", relief="flat",
                     font=("Segoe UI", 10), highlightthickness=1, highlightbackground="#5b1a7a",
                     highlightcolor=C_PINK)
        e.pack(side="left", fill="x", expand=True, ipady=5)
        b = self.make_button(row, "BROWSE", browse_cmd, primary=False)
        b.configure(padx=12, pady=4)
        b.pack(side="left", padx=(8, 0))

    def check(self, text, var):
        tk.Checkbutton(self.content, text=text, variable=var, bg=C_CARD, fg=C_TEXT, selectcolor=C_FIELD,
                       activebackground=C_CARD, activeforeground=C_YELLOW, font=("Segoe UI", 10),
                       anchor="w", bd=0, highlightthickness=0, cursor="hand2").pack(fill="x", pady=3)

    # -------------------------------------------------------------- pages
    def clear(self):
        for w in self.content.winfo_children():
            w.destroy()

    def show_page(self, n):
        self.page = n
        self.clear()
        total = 4
        self.step_lbl.configure(text=f"STEP {min(n + 1, total)} / {total}" if n < 4 else "COMPLETE")
        self.btn_cancel.pack_forget()
        self.btn_back.pack_forget()
        self.btn_next.pack_forget()
        self.btn_next.configure(state="normal")

        if n == 0:
            self.heading("WELCOME TO THE\nVICTORY LAUNCHER")
            self.body("One clean window for victory.exe: pick resolution, DLSS and frame generation, "
                      "preload shaders and grab the extra files, then hit Play.")
            self.body("This wizard installs the launcher and adds shortcuts. It takes a few seconds.")
            self.btn_cancel.pack(side="left")
            self.btn_next.configure(text="NEXT  ▸")
            self.btn_next.pack(side="right")
        elif n == 1:
            self.heading("WHERE TO?")
            self.field_row("INSTALL FOLDER", self.v_dir, self.browse_dir)
            self.field_row("VICTORY.EXE (OPTIONAL)", self.v_src, self.browse_src)
            self.body("If victory.exe is selected it is copied into the install folder. "
                      "Leave it empty if it's already there; you can also set it later in the launcher.")
            self.btn_cancel.pack(side="left")
            self.btn_next.configure(text="NEXT  ▸")
            self.btn_next.pack(side="right")
            self.btn_back.pack(side="right", padx=(0, 10))
        elif n == 2:
            self.heading("SHORTCUTS")
            self.check("Desktop shortcut", self.v_desktop)
            self.check("Start menu shortcut", self.v_start)
            self.check("Launch when finished", self.v_launch)
            self.btn_cancel.pack(side="left")
            self.btn_next.configure(text="INSTALL")
            self.btn_next.pack(side="right")
            self.btn_back.pack(side="right", padx=(0, 10))
        elif n == 3:
            self.heading("INSTALLING…")
            self.status = tk.Label(self.content, text="Starting…", bg=C_CARD, fg=C_BODY,
                                   font=("Segoe UI", 10), anchor="w")
            self.status.pack(fill="x", pady=(0, 8))
            self.pbar = tk.Canvas(self.content, width=490, height=20, bg=C_FIELD, highlightthickness=0)
            self.pbar.pack(anchor="w")
            self.pct = 0
            self.draw_progress()
            self.logbox = tk.Label(self.content, text="", bg=C_CARD, fg="#8f7bbf", font=("Consolas", 9),
                                   justify="left", anchor="nw")
            self.logbox.pack(fill="both", expand=True, pady=(10, 0))
            self.btn_next.configure(text="PLEASE WAIT", state="disabled")
            self.btn_next.pack(side="right")
        else:
            self.heading("YOU'RE ALL SET.")
            self.body(f"{APP_NAME} is installed in:\n{self.dest_final}")
            if getattr(self, "warn", ""):
                tk.Label(self.content, text=self.warn, bg=C_CARD, fg=C_YELLOW, font=("Segoe UI", 9),
                         justify="left", anchor="w", wraplength=490).pack(fill="x", pady=(0, 6))
            self.check("Launch Victory Launcher now", self.v_launch)
            self.btn_next.configure(text="FINISH")
            self.btn_next.pack(side="right")

    def draw_progress(self):
        c = self.pbar
        c.delete("all")
        full = int(490 * self.pct / 100)
        for x in range(0, full, 4):
            c.create_rectangle(x, 0, min(x + 4, full), 20, fill=lerp_color(C_PINK, C_YELLOW, x / 490), outline="")
        c.create_text(245, 10, text=f"{int(self.pct)}%", fill="white", font=("Segoe UI", 9, "bold"))

    # ----------------------------------------------------------- actions
    def browse_dir(self):
        d = filedialog.askdirectory(title="Install folder", initialdir=self.v_dir.get() or None)
        if d:
            self.v_dir.set(os.path.normpath(d))

    def browse_src(self):
        p = filedialog.askopenfilename(title="Select victory.exe", filetypes=[("Executable", "*.exe"), ("All", "*.*")])
        if p:
            self.v_src.set(os.path.normpath(p))

    def on_back(self):
        if self.page > 0 and not self.installing:
            self.show_page(self.page - 1)

    def on_cancel(self):
        if self.installing:
            return
        if self.page >= 4 or messagebox.askyesno(APP_NAME, "Quit setup?"):
            self.destroy()

    def on_next(self):
        if self.page == 1:
            if not self.v_dir.get().strip():
                messagebox.showerror(APP_NAME, "Choose an install folder.")
                return
            src = self.v_src.get().strip()
            if src and not os.path.isfile(src):
                messagebox.showerror(APP_NAME, "victory.exe was not found at that path.")
                return
            self.show_page(2)
        elif self.page == 2:
            self.start_install()
        elif self.page == 4:
            if self.v_launch.get():
                try:
                    subprocess.Popen([os.path.join(self.dest_final, LAUNCHER_EXE)], cwd=self.dest_final)
                except Exception as e:
                    messagebox.showerror(APP_NAME, f"Could not start the launcher:\n{e}")
            self.destroy()
        else:
            self.show_page(self.page + 1)

    # ---------------------------------------------------------- install
    def start_install(self):
        self.installing = True
        self.warn = ""
        self.dest_final = os.path.normpath(self.v_dir.get().strip())
        self.show_page(3)
        args = (self.dest_final, self.v_src.get().strip(), self.v_desktop.get(), self.v_start.get())
        threading.Thread(target=self.worker, args=args, daemon=True).start()

    def worker(self, dest, src, want_desktop, want_start):
        q = self.q

        def step(pct, msg):
            q.put(("step", pct, msg))
            time.sleep(0.35)

        installed = []
        lnks = []
        warn = ""
        try:
            step(8, "Creating folder")
            os.makedirs(dest, exist_ok=True)

            step(30, "Installing launcher")
            payload = resource_path(LAUNCHER_EXE)
            if not os.path.isfile(payload):
                raise FileNotFoundError("Launcher payload is missing from this installer.")
            target_launcher = os.path.join(dest, LAUNCHER_EXE)
            shutil.copy2(payload, target_launcher)
            installed.append(target_launcher)

            target_victory = os.path.join(dest, "victory.exe")
            if src and os.path.normcase(os.path.abspath(src)) != os.path.normcase(os.path.abspath(target_victory)):
                step(55, "Copying victory.exe")
                shutil.copy2(src, target_victory)
                installed.append(target_victory)
            elif os.path.isfile(target_victory):
                step(55, "victory.exe found")
            else:
                step(55, "victory.exe not found (set it in the launcher)")
                warn = "victory.exe wasn't found: choose it in the launcher under Files."

            if os.path.isfile(target_victory):
                cfg = os.path.join(dest, "victory_launcher.json")
                if not os.path.exists(cfg):
                    import json
                    with open(cfg, "w", encoding="utf-8") as f:
                        json.dump({"victory": target_victory}, f, indent=2)
                    installed.append(cfg)

            step(72, "Creating shortcuts")
            if IS_WIN and (want_desktop or want_start):
                lnks = self.make_shortcuts(target_launcher, dest, want_desktop, want_start)

            step(88, "Registering uninstaller")
            self.write_uninstaller(dest, installed, lnks)

            step(100, "Done")
            q.put(("done", warn, None))
        except Exception as e:
            q.put(("error", str(e), None))

    def make_shortcuts(self, target, wd, desktop, start):
        def esc(s):
            return s.replace("'", "''")

        ps = [
            "$ws = New-Object -ComObject WScript.Shell",
            "function Mk($dir) { $p = Join-Path $dir 'Victory Launcher.lnk'; "
            f"$s = $ws.CreateShortcut($p); $s.TargetPath = '{esc(target)}'; $s.WorkingDirectory = '{esc(wd)}'; "
            "$s.Save(); Write-Output $p }",
        ]
        if desktop:
            ps.append("Mk ([Environment]::GetFolderPath('Desktop'))")
        if start:
            ps.append("Mk ([Environment]::GetFolderPath('Programs'))")
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "; ".join(ps)],
                               capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
            return [ln.strip() for ln in r.stdout.splitlines() if ln.strip().lower().endswith(".lnk")]
        except Exception:
            return []

    def write_uninstaller(self, dest, installed, lnks):
        bat = os.path.join(dest, "uninstall.bat")
        lines = ["@echo off", f'taskkill /im {LAUNCHER_EXE} /f >nul 2>nul']
        for p in installed + lnks:
            lines.append(f'del /q "{p}" >nul 2>nul')
        lines.append(f'reg delete "HKCU\\{REG_KEY}" /f >nul 2>nul')
        lines.append("cd /d \"%TEMP%\"")
        lines.append(f'rmdir "{dest}" >nul 2>nul')
        lines.append('(goto) 2>nul & del /q "%~f0"')
        with open(bat, "w", encoding="utf-8") as f:
            f.write("\r\n".join(lines) + "\r\n")
        if winreg:
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
                    winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
                    winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'"{bat}"')
                    winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, dest)
                    winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, os.path.join(dest, LAUNCHER_EXE))
                    winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
                    winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
            except OSError:
                pass

    def poll(self):
        try:
            while True:
                kind, a, b = self.q.get_nowait()
                if kind == "step":
                    self.pct = a
                    self.status.configure(text=b)
                    self.logbox.configure(text=self.logbox.cget("text") + f"> {b}\n")
                    self.draw_progress()
                elif kind == "done":
                    self.installing = False
                    self.warn = a or ""
                    self.after(500, lambda: self.show_page(4))
                elif kind == "error":
                    self.installing = False
                    messagebox.showerror(APP_NAME, f"Installation failed:\n{a}")
                    self.show_page(2)
        except queue.Empty:
            pass
        self.after(60, self.poll)


if __name__ == "__main__":
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    Setup().mainloop()
