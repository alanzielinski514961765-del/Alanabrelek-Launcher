import json
import os
import random
import shutil
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
from tkinter import filedialog

import customtkinter as ctk
import minecraft_launcher_lib

try:
    from PIL import Image
except Exception:
    Image = None

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")

APP_TITLE = "Emerald-Launcher"
MR_API = "https://api.modrinth.com/v2"
MR_UA = "EmeraldLauncher/1.0 (dev@emerald.local)"
LOADERS = ["Vanilla", "Fabric", "Forge", "NeoForge"]
FALLBACK_VERS = [
    "1.21.4",
    "1.21.1",
    "1.20.4",
    "1.20.1",
    "1.19.4",
    "1.18.2",
    "1.16.5",
    "1.8.9",
]


def res_path(name: str) -> str:
    base = getattr(
        sys,
        "_MEIPASS",
        os.path.dirname(os.path.abspath(__file__)),
    )
    return os.path.join(base, name)


def pack_str(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack(">H", len(raw)) + raw


def save_srv(mc_dir: str, addr: str) -> bool:
    dat = os.path.join(mc_dir, "servers.dat")
    if os.path.isfile(dat):
        try:
            with open(dat, "rb") as fh:
                if addr.encode("utf-8") in fh.read():
                    return False
        except OSError:
            pass

    tag = (
        b"\x01" + pack_str("hideAddress") + b"\x00"
        + b"\x08" + pack_str("ip") + pack_str(addr)
        + b"\x08" + pack_str("name") + pack_str(addr)
        + b"\x00"
    )
    arr = b"\x09" + pack_str("servers") + b"\x0a"
    arr += struct.pack(">i", 1) + tag
    doc = b"\x0a" + pack_str("") + arr + b"\x00"

    with open(dat, "wb") as fh:
        fh.write(doc)
    return True


def http_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": MR_UA})
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw)


class EmeraldLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("980x610")
        self.resizable(False, False)
        self.configure(fg_color="#09100d")

        root_dir = os.getenv("APPDATA") or os.path.expanduser("~")
        self.mc_dir = os.path.join(root_dir, ".EmeraldLauncherMC")
        self.skin_dir = os.path.join(self.mc_dir, "skins")
        self.mod_dir = os.path.join(self.mc_dir, "mods")
        self.cfg_file = os.path.join(self.mc_dir, "config.json")
        self.err_file = os.path.join(self.mc_dir, "error.log")

        for folder in (self.mc_dir, self.skin_dir, self.mod_dir):
            os.makedirs(folder, exist_ok=True)

        self._init_icon()
        cfg = self._read_cfg()
        self.ram = int(cfg.get("ram", 4))
        self.ver_pref = cfg.get("ver", "")
        self.ldr_pref = cfg.get("ldr", "Vanilla")
        self.skin_title = cfg.get("skin_title", "Domyślny")
        self.skin_img = cfg.get("skin_img", "")
        self.nick_pref = cfg.get("nick", "")

        self.sparks = []
        self.tabs = {}
        self.pages = {}

        self._ui_top()
        self._ui_pages()
        self._show_page("Dom")
        self._init_sparks()
        self._step_sparks()
        threading.Thread(target=self._bg_versions, daemon=True).start()

    def _init_icon(self):
        try:
            ico = res_path("icon.ico")
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            pass

    def _read_cfg(self) -> dict:
        if os.path.isfile(self.cfg_file):
            try:
                with open(self.cfg_file, "r", encoding="utf-8") as fh:
                    return json.load(fh)
            except Exception:
                pass
        return {}

    def _write_cfg(self):
        payload = {
            "nick": self.ed_nick.get().strip(),
            "ver": self.dd_ver.get(),
            "ldr": self.dd_ldr.get(),
            "ram": self.ram,
            "skin_title": self.skin_title,
            "skin_img": self.skin_img,
        }
        try:
            with open(self.cfg_file, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _ui_top(self):
        bar = ctk.CTkFrame(
            self,
            height=56,
            fg_color="#0e1914",
            corner_radius=0,
            border_width=1,
            border_color="#1c382b",
        )
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        ctk.CTkLabel(
            bar,
            text="◆ EMERALD LAUNCHER",
            font=("Consolas", 18, "bold"),
            text_color="#2ecc71",
        ).pack(side="left", padx=18)

        nav = ctk.CTkFrame(bar, fg_color="transparent")
        nav.pack(side="left", padx=10)

        names = ["Dom", "Skiny", "Mody", "Serwery", "RAM"]
        for label in names:
            btn = ctk.CTkButton(
                nav,
                text=label,
                font=("Consolas", 12, "bold"),
                height=34,
                corner_radius=8,
                fg_color="transparent",
                hover_color="#172b22",
                text_color="#9bb8aa",
                command=lambda p=label: self._show_page(p),
            )
            btn.pack(side="left", padx=4)
            self.tabs[label] = btn

        ctk.CTkLabel(
            bar,
            text="OFFLINE",
            font=("Consolas", 11, "bold"),
            text_color="#07120c",
            fg_color="#2ecc71",
            corner_radius=6,
            padx=10,
            pady=3,
        ).pack(side="right", padx=18)

    def _show_page(self, name: str):
        for key, frame in self.pages.items():
            if key == name:
                frame.pack(fill="both", expand=True, padx=18, pady=16)
            else:
                frame.pack_forget()

        for key, btn in self.tabs.items():
            active = key == name
            fg = "#1a3328" if active else "transparent"
            col = "#2ecc71" if active else "#9bb8aa"
            btn.configure(fg_color=fg, text_color=col)

        if name == "Mody":
            self._sync_mods()

    def _ui_pages(self):
        wrap = ctk.CTkFrame(self, fg_color="transparent")
        wrap.pack(fill="both", expand=True)

        for name in ["Dom", "Skiny", "Mody", "Serwery", "RAM"]:
            self.pages[name] = ctk.CTkFrame(wrap, fg_color="transparent")

        self._page_home(self.pages["Dom"])
        self._page_skin(self.pages["Skiny"])
        self._page_mods(self.pages["Mody"])
        self._page_srv(self.pages["Serwery"])
        self._page_ram(self.pages["RAM"])

    def _page_home(self, parent):
        left = ctk.CTkFrame(
            parent,
            width=520,
            fg_color="#0f1b16",
            corner_radius=16,
            border_width=1,
            border_color="#1e3b2e",
        )
        left.pack(side="left", fill="both", expand=True, padx=(0, 14))
        left.pack_propagate(False)

        self.cvs = ctk.CTkCanvas(
            left,
            width=480,
            height=410,
            bg="#08100d",
            highlightthickness=1,
            highlightbackground="#1e3b2e",
        )
        self.cvs.pack(pady=(16, 10))
        self._draw_scene()

        strip = ctk.CTkFrame(left, fg_color="#14261e", corner_radius=10)
        strip.pack(fill="x", padx=20, pady=(0, 14))
        self.lbl_skin_home = ctk.CTkLabel(
            strip,
            text=f"Skin: {self.skin_title} | Offline",
            font=("Consolas", 12),
            text_color="#b4dec8",
        )
        self.lbl_skin_home.pack(pady=10)

        right = ctk.CTkFrame(
            parent,
            width=400,
            fg_color="#0f1b16",
            corner_radius=16,
            border_width=1,
            border_color="#1e3b2e",
        )
        right.pack(side="right", fill="both")
        right.pack_propagate(False)

        ctk.CTkLabel(
            right,
            text="START GRY",
            font=("Consolas", 20, "bold"),
            text_color="#ffffff",
        ).pack(pady=(18, 10))

        self.ed_nick = ctk.CTkEntry(
            right,
            placeholder_text="Twój nick...",
            font=("Consolas", 13),
            width=344,
            height=38,
            fg_color="#08100d",
            border_color="#234737",
        )
        self.ed_nick.pack(pady=(0, 10))
        if self.nick_pref:
            self.ed_nick.insert(0, self.nick_pref)

        pick_row = ctk.CTkFrame(right, fg_color="transparent")
        pick_row.pack(fill="x", padx=28, pady=(0, 4))

        self.dd_ver = ctk.CTkOptionMenu(
            pick_row,
            values=["Ładowanie..."],
            font=("Consolas", 13, "bold"),
            width=186,
            height=38,
            fg_color="#17693a",
            button_color="#12522d",
            button_hover_color="#0d3d21",
            command=self._on_ver,
        )
        self.dd_ver.pack(side="left", padx=(0, 8))

        self.dd_ldr = ctk.CTkOptionMenu(
            pick_row,
            values=LOADERS,
            font=("Consolas", 13, "bold"),
            width=150,
            height=38,
            fg_color="#193327",
            button_color="#12261d",
            button_hover_color="#0c1a14",
            command=self._on_ldr,
        )
        if self.ldr_pref in LOADERS:
            self.dd_ldr.set(self.ldr_pref)
        self.dd_ldr.pack(side="right")

        self.lbl_ver = ctk.CTkLabel(
            right,
            text="Wersja: sprawdzanie...",
            font=("Consolas", 11),
            text_color="#8aa899",
        )
        self.lbl_ver.pack(pady=(4, 8))

        self.lbl_ldr = ctk.CTkLabel(
            right,
            text=self._ldr_note(self.dd_ldr.get()),
            font=("Consolas", 11),
            text_color="#7fc9a3",
            wraplength=340,
        )
        self.lbl_ldr.pack(pady=(0, 12))

        self.btn_play = ctk.CTkButton(
            right,
            text="▶ GRAJ",
            font=("Consolas", 18, "bold"),
            width=344,
            height=52,
            corner_radius=12,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self._on_play,
        )
        self.btn_play.pack(pady=(4, 8))

        self.lbl_run = ctk.CTkLabel(
            right,
            text="Gotowy",
            font=("Consolas", 11),
            text_color="#c6d9cf",
            wraplength=344,
        )
        self.lbl_run.pack(pady=(4, 4))

        self.prog = ctk.CTkProgressBar(
            right,
            width=344,
            progress_color="#2ecc71",
        )
        self.prog.set(0)
        self.prog.pack(pady=(2, 14))

        box_row = ctk.CTkFrame(right, fg_color="transparent")
        box_row.pack(fill="x", padx=28, pady=(4, 12))

        self.box_ram = self._stat_tile(box_row, f"{self.ram} GB", "RAM")
        self.box_ram.pack(side="left", expand=True, padx=(0, 5))

        self.box_ldr = self._stat_tile(
            box_row,
            self.dd_ldr.get().upper(),
            "LOADER",
        )
        self.box_ldr.pack(side="left", expand=True, padx=5)

        self.box_mod = self._stat_tile(
            box_row,
            f"{self._mod_total()} MODY",
            "MODS",
        )
        self.box_mod.pack(side="left", expand=True, padx=(5, 0))

    def _page_skin(self, parent):
        card = ctk.CTkFrame(
            parent,
            fg_color="#0f1b16",
            corner_radius=16,
            border_width=1,
            border_color="#1e3b2e",
        )
        card.pack(fill="both", expand=True)

        ctk.CTkLabel(
            card,
            text="PRZEBIERALNIA (.PNG)",
            font=("Consolas", 20, "bold"),
            text_color="#2ecc71",
        ).pack(pady=(24, 8))

        self.lbl_skin_page = ctk.CTkLabel(
            card,
            text=f"Wybrany skin: {self.skin_title}",
            font=("Consolas", 14, "bold"),
            text_color="#ffffff",
        )
        self.lbl_skin_page.pack(pady=10)

        ctk.CTkButton(
            card,
            text="Wybierz plik (.png)",
            font=("Consolas", 14, "bold"),
            width=240,
            height=44,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self._on_pick_skin,
        ).pack(pady=10)

    def _page_mods(self, parent):
        top = ctk.CTkFrame(
            parent,
            fg_color="#0f1b16",
            corner_radius=14,
            border_width=1,
            border_color="#1e3b2e",
        )
        top.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            top,
            text="MODRINTH — MODY",
            font=("Consolas", 16, "bold"),
            text_color="#2ecc71",
        ).pack(anchor="w", padx=18, pady=(12, 6))

        bar = ctk.CTkFrame(top, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=(0, 10))

        self.ed_mod = ctk.CTkEntry(
            bar,
            placeholder_text="Nazwa moda (np. Sodium, JEI, Iris)...",
            font=("Consolas", 13),
            height=38,
            fg_color="#08100d",
            border_color="#234737",
        )
        self.ed_mod.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.btn_mod = ctk.CTkButton(
            bar,
            text="Szukaj",
            font=("Consolas", 13, "bold"),
            width=140,
            height=38,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self._on_mod_search,
        )
        self.btn_mod.pack(side="right")

        self.lbl_mod = ctk.CTkLabel(
            top,
            text="Na Vanilla mody nie działają — wybierz Fabric, Forge lub NeoForge.",
            font=("Consolas", 11),
            text_color="#f39c12",
        )
        self.lbl_mod.pack(anchor="w", padx=18, pady=(0, 10))

        grid = ctk.CTkFrame(parent, fg_color="transparent")
        grid.pack(fill="both", expand=True)

        self.list_hits = ctk.CTkScrollableFrame(
            grid,
            width=600,
            fg_color="#0f1b16",
            corner_radius=14,
            border_width=1,
            border_color="#1e3b2e",
            label_text="Wyniki",
        )
        self.list_hits.pack(side="left", fill="both", expand=True, padx=(0, 12))

        self.list_mods = ctk.CTkScrollableFrame(
            grid,
            width=310,
            fg_color="#0f1b16",
            corner_radius=14,
            border_width=1,
            border_color="#1e3b2e",
            label_text="Folder mods",
        )
        self.list_mods.pack(side="right", fill="both")

    def _page_srv(self, parent):
        card = ctk.CTkFrame(
            parent,
            fg_color="#0f1b16",
            corner_radius=16,
            border_width=1,
            border_color="#1e3b2e",
        )
        card.pack(fill="both", expand=True)

        ctk.CTkLabel(
            card,
            text="SERWERY (SERVERS.DAT)",
            font=("Consolas", 20, "bold"),
            text_color="#2ecc71",
        ).pack(pady=(24, 10))

        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(pady=10)

        self.ed_srv = ctk.CTkEntry(
            row,
            placeholder_text="Adres IP serwera...",
            font=("Consolas", 13),
            width=350,
            height=40,
            fg_color="#08100d",
            border_color="#234737",
        )
        self.ed_srv.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            row,
            text="Dodaj",
            font=("Consolas", 13, "bold"),
            width=140,
            height=40,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self._on_add_srv,
        ).pack(side="right")

        self.lbl_srv = ctk.CTkLabel(
            card,
            text="Wpisz adres serwera, aby dodać go do listy.",
            font=("Consolas", 12),
            text_color="#9bb8aa",
        )
        self.lbl_srv.pack(pady=12)

    def _page_ram(self, parent):
        card = ctk.CTkFrame(
            parent,
            fg_color="#0f1b16",
            corner_radius=16,
            border_width=1,
            border_color="#1e3b2e",
        )
        card.pack(fill="both", expand=True)

        ctk.CTkLabel(
            card,
            text="USTAWIENIA RAM",
            font=("Consolas", 20, "bold"),
            text_color="#2ecc71",
        ).pack(pady=(24, 10))

        self.lbl_ram_val = ctk.CTkLabel(
            card,
            text=f"RAM: {self.ram} GB",
            font=("Consolas", 15, "bold"),
            text_color="#ffffff",
        )
        self.lbl_ram_val.pack(pady=8)

        sld = ctk.CTkSlider(
            card,
            from_=2,
            to=16,
            number_of_steps=14,
            width=400,
            progress_color="#2ecc71",
            button_color="#27ae60",
            button_hover_color="#1e8449",
            command=self._on_ram,
        )
        sld.set(self.ram)
        sld.pack(pady=10)

        ctk.CTkLabel(
            card,
            text=f"Katalog: {self.mc_dir}",
            font=("Consolas", 11),
            text_color="#8aa899",
        ).pack(pady=8)

    def _stat_tile(self, parent, top_val: str, sub_lbl: str):
        box = ctk.CTkFrame(
            parent,
            fg_color="#08100d",
            corner_radius=10,
            border_width=1,
            border_color="#1e3b2e",
        )
        lbl_v = ctk.CTkLabel(
            box,
            text=top_val,
            font=("Consolas", 11, "bold"),
            text_color="#2ecc71",
        )
        lbl_v.pack(pady=(6, 0))
        ctk.CTkLabel(
            box,
            text=sub_lbl,
            font=("Consolas", 9),
            text_color="#7b9488",
        ).pack(pady=(0, 6))
        box.lbl_v = lbl_v
        return box

    def _ldr_note(self, ldr: str) -> str:
        if ldr == "Vanilla":
            return "Vanilla: czysta gra bez modów."
        return f"{ldr}: instalacja loadera + mody z mods."

    def _on_ldr(self, ldr: str):
        self.lbl_ldr.configure(text=self._ldr_note(ldr))
        self.box_ldr.lbl_v.configure(text=ldr.upper())
        self._write_cfg()

    def _on_ram(self, raw):
        self.ram = int(raw)
        self.lbl_ram_val.configure(text=f"RAM: {self.ram} GB")
        self.box_ram.lbl_v.configure(text=f"{self.ram} GB")
        self._write_cfg()

    def _skin_cols(self):
        base = ("#d9a066", "#2ecc71", "#198754", "#1b2838")
        if not Image or not self.skin_img or not os.path.isfile(self.skin_img):
            return base
        try:
            im = Image.open(self.skin_img).convert("RGBA")

            def at(px, py):
                r, g, b, a = im.getpixel((px, py))
                return None if a < 128 else f"#{r:02x}{g:02x}{b:02x}"

            return (
                at(10, 10) or base[0],
                at(20, 22) or base[1],
                at(44, 22) or base[2],
                at(4, 22) or base[3],
            )
        except Exception:
            return base

    def _draw_scene(self):
        c = self.cvs
        c.delete("all")
        c.create_rectangle(0, 0, 480, 140, fill="#07120e", outline="")
        c.create_rectangle(0, 140, 480, 275, fill="#0b1c15", outline="")
        c.create_rectangle(0, 275, 480, 410, fill="#11291f", outline="")
        c.create_line(0, 275, 480, 275, fill="#2ecc71", width=2)

        gem = [86, 130, 114, 158, 114, 222, 86, 250, 58, 222, 58, 158]
        c.create_polygon(gem, fill="#198754", outline="#2ecc71", width=2)

        face, shirt, arm, leg = self._skin_cols()
        cx = 265

        c.create_rectangle(cx - 32, 84, cx + 32, 148, fill=face, outline="#07120c", width=2)
        c.create_rectangle(cx - 32, 84, cx + 32, 100, fill="#3b2718", outline="")
        c.create_rectangle(cx - 32, 84, cx + 32, 100, fill="#3b2718", outline="")
        c.create_rectangle(cx - 20, 114, cx - 8, 124, fill="#ffffff", outline="")
        c.create_rectangle(cx - 16, 114, cx - 8, 124, fill="#1e3799", outline="")
        c.create_rectangle(cx + 8, 114, cx + 20, 124, fill="#ffffff", outline="")
        c.create_rectangle(cx + 8, 114, cx + 16, 124, fill="#1e3799", outline="")
        c.create_rectangle(cx - 36, 150, cx + 36, 240, fill=shirt, outline="#07120c", width=2)
        c.create_rectangle(cx - 62, 152, cx - 38, 234, fill=arm, outline="#07120c", width=2)
        c.create_rectangle(cx + 38, 152, cx + 62, 234, fill=arm, outline="#07120c", width=2)
        c.create_rectangle(cx - 34, 242, cx - 2, 326, fill=leg, outline="#07120c", width=2)
        c.create_rectangle(cx + 2, 242, cx + 34, 326, fill=leg, outline="#07120c", width=2)

    def _init_sparks(self):
        self.sparks.clear()
        for _ in range(16):
            sx = random.randint(10, 470)
            sy = random.randint(10, 390)
            sz = random.choice([3, 4])
            spd = random.uniform(0.7, 1.5)
            dot = self.cvs.create_rectangle(sx, sy, sx + sz, sy + sz, fill="#2ecc71", outline="")
            self.sparks.append([dot, spd, sz])

    def _step_sparks(self):
        try:
            for item in self.sparks:
                dot, spd, sz = item
                self.cvs.move(dot, 0, -spd)
                pos = self.cvs.coords(dot)
                if pos and pos[1] < 0:
                    nx = random.randint(10, 470)
                    self.cvs.coords(dot, nx, 395, nx + sz, 395 + sz)
        except Exception:
            pass
        self.after(65, self._step_sparks)
        
