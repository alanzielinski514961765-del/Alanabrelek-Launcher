import json
import os
import random
import shutil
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
from PIL import Image, ImageDraw

APP_NAME = "Emerald Launcher"
MR_API = "https://api.modrinth.com/v2"
MR_UA = "EmeraldLauncher/1.0 (github.com/Emerald-Launcher)"
LOADERS = ["Vanilla", "Fabric", "Forge", "NeoForge"]
FALLBACK_VERS = [
    "1.21.4",
    "1.21.3",
    "1.21.1",
    "1.21",
    "1.20.6",
    "1.20.4",
    "1.20.1",
    "1.19.4",
    "1.19.2",
    "1.18.2",
    "1.16.5",
    "1.12.2",
]


def default_mc_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, ".emerald_minecraft")
    return os.path.join(os.path.expanduser("~"), ".emerald_minecraft")


def http_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": MR_UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def save_srv(mc_dir: str, addr: str) -> bool:
    addr = addr.strip()
    if not addr:
        return False
    dat_path = os.path.join(mc_dir, "servers.dat")
    txt_path = os.path.join(mc_dir, "emerald_servers.txt")
    existing = []
    if os.path.isfile(txt_path):
        try:
            with open(txt_path, "r", encoding="utf-8") as fh:
                existing = [line.strip() for line in fh if line.strip()]
        except Exception:
            existing = []
    if addr in existing:
        return False
    existing.append(addr)
    with open(txt_path, "w", encoding="utf-8") as fh:
        for item in existing:
            fh.write(item + "\n")
    try:
        if not os.path.isfile(dat_path):
            with open(dat_path, "wb") as fh:
                fh.write(b"\x0a\x00\x00\x09\x00\x07servers\x00\x00\x00\x00\x00")
    except Exception:
        pass
    return True


def make_skin_preview(skin_path: str | None) -> Image.Image:
    img = Image.new("RGBA", (180, 260), (10, 20, 16, 0))
    draw = ImageDraw.Draw(img)

    head_color = (198, 150, 118, 255)
    hair_color = (46, 125, 82, 255)
    shirt_color = (26, 145, 92, 255)
    pants_color = (28, 52, 74, 255)

    if skin_path and os.path.isfile(skin_path):
        try:
            with Image.open(skin_path).convert("RGBA") as sk:
                if sk.width >= 64 and sk.height >= 32:
                    face = sk.crop((8, 8, 16, 16)).resize((48, 48), Image.Resampling.NEAREST)
                    torso = sk.crop((20, 20, 28, 32)).resize((48, 64), Image.Resampling.NEAREST)
                    arm = sk.crop((44, 20, 48, 32)).resize((24, 64), Image.Resampling.NEAREST)
                    leg = sk.crop((4, 20, 8, 32)).resize((24, 68), Image.Resampling.NEAREST)

                    draw.rectangle((66, 152, 90, 220), fill=pants_color)
                    draw.rectangle((90, 152, 114, 220), fill=pants_color)
                    img.paste(leg, (66, 152), leg)
                    img.paste(leg, (90, 152), leg)

                    img.paste(torso, (66, 88), torso)
                    img.paste(arm, (42, 88), arm)
                    img.paste(arm, (114, 88), arm)
                    img.paste(face, (66, 40), face)
                    return img
        except Exception:
            pass

    draw.rectangle((66, 40, 114, 88), fill=head_color)
    draw.rectangle((66, 40, 114, 52), fill=hair_color)
    draw.rectangle((66, 88, 114, 152), fill=shirt_color)
    draw.rectangle((42, 88, 66, 152), fill=shirt_color)
    draw.rectangle((114, 88, 138, 152), fill=shirt_color)
    draw.rectangle((66, 152, 90, 220), fill=pants_color)
    draw.rectangle((90, 152, 114, 220), fill=pants_color)
    return img


class EmeraldLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")

        self.title(APP_NAME)
        self.geometry("1040x660")
        self.minsize(920, 580)
        self.configure(fg_color="#07110d")

        self.mc_dir = default_mc_dir()
        self.mod_dir = os.path.join(self.mc_dir, "mods")
        self.skin_dir = os.path.join(self.mc_dir, "emerald_skins")
        self.cfg_file = os.path.join(self.mc_dir, "emerald_config.json")
        self.err_file = os.path.join(self.mc_dir, "emerald_errors.log")

        os.makedirs(self.mc_dir, exist_ok=True)
        os.makedirs(self.mod_dir, exist_ok=True)
        os.makedirs(self.skin_dir, exist_ok=True)

        cfg = self._read_cfg()
        self.nick_pref = cfg.get("nick", "Steve")
        self.ver_pref = cfg.get("version", "1.21.4")
        self.ldr_pref = cfg.get("loader", "Fabric") if cfg.get("loader") in LOADERS else "Fabric"
        self.ram = int(cfg.get("ram", 4))
        self.skin_img = cfg.get("skin_img") if cfg.get("skin_img") and os.path.isfile(cfg.get("skin_img")) else None
        self.skin_title = cfg.get("skin_title", "Domyślny")

        self.sparks = []
        self._scene_photo = None
        self.pages = {}
        self.nav_btns = {}

        self._build_ui()
        self._show_page("home")
        self._sync_mods()
        self._draw_scene()
        self._init_sparks()
        self._step_sparks()

        threading.Thread(target=self._bg_versions, daemon=True).start()

    def _read_cfg(self) -> dict:
        if os.path.isfile(self.cfg_file):
            try:
                with open(self.cfg_file, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
        return {}

    def _write_cfg(self):
        data = {
            "nick": self.ed_nick.get().strip() or "Steve",
            "version": self.dd_ver.get(),
            "loader": self.dd_ldr.get(),
            "ram": self.ram,
            "skin_img": self.skin_img,
            "skin_title": self.skin_title,
        }
        try:
            with open(self.cfg_file, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _make_stat_box(self, parent, title: str, val: str, sub: str):
        box = ctk.CTkFrame(parent, fg_color="#0e1f18", border_color="#1d4433", border_width=1, corner_radius=12)
        ctk.CTkLabel(box, text=title, font=("Consolas", 10, "bold"), text_color="#7ea392", anchor="w").pack(fill="x", padx=12, pady=(10, 2))
        lbl_v = ctk.CTkLabel(box, text=val, font=("Consolas", 18, "bold"), text_color="#2ecc71", anchor="w")
        lbl_v.pack(fill="x", padx=12)
        lbl_s = ctk.CTkLabel(box, text=sub, font=("Consolas", 10), text_color="#98b8a9", anchor="w")
        lbl_s.pack(fill="x", padx=12, pady=(0, 10))
        box.lbl_v = lbl_v
        box.lbl_s = lbl_s
        return box

    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, width=210, fg_color="#0a1611", corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(sidebar, text="EMERALD", font=("Consolas", 22, "bold"), text_color="#2ecc71").pack(pady=(22, 0))
        ctk.CTkLabel(sidebar, text="LAUNCHER", font=("Consolas", 13, "bold"), text_color="#89b59f").pack(pady=(0, 20))

        nav_items = [
            ("home", "Główna"),
            ("mods", "Mody"),
            ("servers", "Serwery"),
            ("skin", "Skin"),
            ("settings", "Ustawienia"),
        ]
        for key, label in nav_items:
            btn = ctk.CTkButton(
                sidebar,
                text=label,
                height=38,
                anchor="w",
                font=("Consolas", 13, "bold"),
                fg_color="transparent",
                text_color="#b8d1c5",
                hover_color="#132b20",
                command=lambda k=key: self._show_page(k),
            )
            btn.pack(fill="x", padx=12, pady=4)
            self.nav_btns[key] = btn

        ctk.CTkLabel(sidebar, text="NICK GRACZA", font=("Consolas", 10, "bold"), text_color="#789c8b", anchor="w").pack(fill="x", padx=16, pady=(18, 4))
        self.ed_nick = ctk.CTkEntry(sidebar, height=34, font=("Consolas", 12), fg_color="#0e1f18", border_color="#23523d", text_color="white")
        self.ed_nick.insert(0, self.nick_pref)
        self.ed_nick.pack(fill="x", padx=16)

        ctk.CTkLabel(sidebar, text="WERSJA", font=("Consolas", 10, "bold"), text_color="#789c8b", anchor="w").pack(fill="x", padx=16, pady=(12, 4))
        self.dd_ver = ctk.CTkOptionMenu(
            sidebar,
            values=["Ładowanie..."],
            height=34,
            font=("Consolas", 12),
            fg_color="#0e1f18",
            button_color="#1c4733",
            button_hover_color="#255c43",
            dropdown_fg_color="#0e1f18",
            command=self._on_ver,
        )
        self.dd_ver.set(self.ver_pref if self.ver_pref else "Ładowanie...")
        self.dd_ver.pack(fill="x", padx=16)

        ctk.CTkLabel(sidebar, text="LOADER", font=("Consolas", 10, "bold"), text_color="#789c8b", anchor="w").pack(fill="x", padx=16, pady=(12, 4))
        self.dd_ldr = ctk.CTkOptionMenu(
            sidebar,
            values=LOADERS,
            height=34,
            font=("Consolas", 12),
            fg_color="#0e1f18",
            button_color="#1c4733",
            button_hover_color="#255c43",
            dropdown_fg_color="#0e1f18",
            command=lambda _: self._write_cfg(),
        )
        self.dd_ldr.set(self.ldr_pref)
        self.dd_ldr.pack(fill="x", padx=16)

        self.lbl_ver = ctk.CTkLabel(sidebar, text="Wersja: sprawdzanie...", font=("Consolas", 10), text_color="#8aa899", anchor="w")
        self.lbl_ver.pack(fill="x", padx=16, pady=(10, 0))

        self.prog = ctk.CTkProgressBar(sidebar, height=8, progress_color="#2ecc71", fg_color="#13291f")
        self.prog.set(0)
        self.prog.pack(fill="x", padx=16, pady=(14, 6))

        self.lbl_run = ctk.CTkLabel(sidebar, text="Gotowy do startu.", font=("Consolas", 10), text_color="#9ec0b0", wraplength=178, justify="left")
        self.lbl_run.pack(fill="x", padx=16)

        self.btn_play = ctk.CTkButton(
            sidebar,
            text="GRAJ",
            height=46,
            font=("Consolas", 16, "bold"),
            fg_color="#2ecc71",
            text_color="#06120b",
            hover_color="#25b863",
            command=self._on_play,
        )
        self.btn_play.pack(fill="x", padx=14, pady=(14, 16))

        container = ctk.CTkFrame(self, fg_color="#07110d", corner_radius=0)
        container.grid(row=0, column=1, sticky="nsew", padx=12, pady=12)
        container.grid_columnconfigure(0, weight=1)
        container.grid_rowconfigure(0, weight=1)

        for name in ["home", "mods", "servers", "skin", "settings"]:
            frame = ctk.CTkFrame(container, fg_color="transparent")
            frame.grid(row=0, column=0, sticky="nsew")
            self.pages[name] = frame

        self._build_home(self.pages["home"])
        self._build_mods(self.pages["mods"])
        self._build_servers(self.pages["servers"])
        self._build_skin(self.pages["skin"])
        self._build_settings(self.pages["settings"])

    def _show_page(self, name: str):
        for key, frame in self.pages.items():
            if key == name:
                frame.tkraise()
        for key, btn in self.nav_btns.items():
            if key == name:
                btn.configure(fg_color="#153326", text_color="#2ecc71")
            else:
                btn.configure(fg_color="transparent", text_color="#b8d1c5")

    def _build_home(self, parent):
        parent.grid_columnconfigure(0, weight=3)
        parent.grid_columnconfigure(1, weight=2)
        parent.grid_rowconfigure(1, weight=1)

        stats = ctk.CTkFrame(parent, fg_color="transparent")
        stats.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        for i in range(3):
            stats.grid_columnconfigure(i, weight=1)

        self.box_ram = self._make_stat_box(stats, "PAMIĘĆ RAM", f"{self.ram} GB", "Limit JVM (-Xmx)")
        self.box_ram.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.box_mod = self._make_stat_box(stats, "MODY .JAR", f"{self._mod_total()} MODY", "Folder mods/")
        self.box_mod.grid(row=0, column=1, sticky="ew", padx=6)

        self.box_mode = self._make_stat_box(stats, "TRYB", "OFFLINE", "Konto lokalne")
        self.box_mode.grid(row=0, column=2, sticky="ew", padx=(6, 0))

        self.cvs = ctk.CTkCanvas(parent, width=480, height=400, bg="#08130e", highlightthickness=1, highlightbackground="#1c4231")
        self.cvs.grid(row=1, column=0, sticky="nsew", padx=(0, 8))

        side = ctk.CTkFrame(parent, fg_color="#0e1f18", border_color="#1d4433", border_width=1, corner_radius=12)
        side.grid(row=1, column=1, sticky="nsew", padx=(8, 0))

        ctk.CTkLabel(side, text="PODGLĄD PROFILU", font=("Consolas", 14, "bold"), text_color="#2ecc71").pack(pady=(18, 6))
        self.lbl_skin_home = ctk.CTkLabel(side, text=f"Skin: {self.skin_title} | Offline", font=("Consolas", 11), text_color="#9ec0b0")
        self.lbl_skin_home.pack(pady=(0, 10))

        ctk.CTkLabel(
            side,
            text="1. Wybierz nick, wersję i loader po lewej.\n2. Pobieraj mody z Modrinth w zakładce Mody.\n3. Kliknij GRAJ, aby zainstalować i uruchomić.",
            font=("Consolas", 11),
            text_color="#b6d1c4",
            justify="left",
        ).pack(padx=16, pady=10, anchor="w")

        ctk.CTkButton(
            side,
            text="Zmień skin PNG",
            height=34,
            font=("Consolas", 12, "bold"),
            fg_color="#163829",
            hover_color="#1e4d38",
            command=lambda: self._show_page("skin"),
        ).pack(padx=16, pady=(12, 6), fill="x")

        ctk.CTkButton(
            side,
            text="Otwórz folder gry",
            height=34,
            font=("Consolas", 12),
            fg_color="#10261c",
            hover_color="#183829",
            command=self._open_mc_dir,
        ).pack(padx=16, pady=6, fill="x")

    def _open_mc_dir(self):
        try:
            if sys.platform == "win32":
                os.startfile(self.mc_dir)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.mc_dir])
            else:
                subprocess.Popen(["xdg-open", self.mc_dir])
        except Exception:
            pass

    def _build_mods(self, parent):
        parent.grid_columnconfigure(0, weight=3)
        parent.grid_columnconfigure(1, weight=2)
        parent.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(parent, fg_color="#0e1f18", border_color="#1d4433", border_width=1, corner_radius=12)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        top.grid_columnconfigure(0, weight=1)

        self.ed_mod = ctk.CTkEntry(top, height=36, placeholder_text="Szukaj moda na Modrinth (np. Sodium, Iris, JEI)...", font=("Consolas", 12), fg_color="#08120d", border_color="#23523d")
        self.ed_mod.grid(row=0, column=0, sticky="ew", padx=(12, 8), pady=10)
        self.ed_mod.bind("<Return>", lambda _: self._on_mod_search())

        self.btn_mod = ctk.CTkButton(top, text="Szukaj", width=110, height=36, font=("Consolas", 12, "bold"), fg_color="#2ecc71", text_color="#07120c", hover_color="#25b863", command=self._on_mod_search)
        self.btn_mod.grid(row=0, column=1, padx=(0, 12), pady=10)

        self.lbl_mod = ctk.CTkLabel(top, text="Wyszukiwarka Modrinth dopasowana do wybranej wersji i loadera.", font=("Consolas", 10), text_color="#8aa899", anchor="w")
        self.lbl_mod.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))

        self.list_hits = ctk.CTkScrollableFrame(parent, fg_color="#0e1f18", border_color="#1d4433", border_width=1, corner_radius=12)
        self.list_hits.grid(row=1, column=0, sticky="nsew", padx=(0, 8))

        self.list_mods = ctk.CTkScrollableFrame(parent, fg_color="#0e1f18", border_color="#1d4433", border_width=1, corner_radius=12)
        self.list_mods.grid(row=1, column=1, sticky="nsew", padx=(8, 0))

    def _build_servers(self, parent):
        box = ctk.CTkFrame(parent, fg_color="#0e1f18", border_color="#1d4433", border_width=1, corner_radius=12)
        box.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(box, text="SZYBKIE DODAWANIE SERWERA", font=("Consolas", 16, "bold"), text_color="#2ecc71").pack(pady=(24, 8))
        ctk.CTkLabel(box, text="Adres zostanie zapisany do listy lokalnej i pliku gry.", font=("Consolas", 11), text_color="#98b8a9").pack(pady=(0, 16))

        self.ed_srv = ctk.CTkEntry(box, width=380, height=38, placeholder_text="np. mc.hypixel.net lub 127.0.0.1:25565", font=("Consolas", 12), fg_color="#08120d", border_color="#23523d")
        self.ed_srv.pack(pady=6)
        self.ed_srv.bind("<Return>", lambda _: self._on_add_srv())

        ctk.CTkButton(box, text="Dodaj serwer", width=180, height=38, font=("Consolas", 13, "bold"), fg_color="#2ecc71", text_color="#07120c", hover_color="#25b863", command=self._on_add_srv).pack(pady=12)

        self.lbl_srv = ctk.CTkLabel(box, text="", font=("Consolas", 12), text_color="#2ecc71")
        self.lbl_srv.pack(pady=6)

    def _build_skin(self, parent):
        box = ctk.CTkFrame(parent, fg_color="#0e1f18", border_color="#1d4433", border_width=1, corner_radius=12)
        box.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(box, text="MENEDŻER SKINA PNG", font=("Consolas", 16, "bold"), text_color="#2ecc71").pack(pady=(24, 8))
        self.lbl_skin_page = ctk.CTkLabel(box, text=f"Wybrany skin: {self.skin_title}", font=("Consolas", 12), text_color="#9ec0b0")
        self.lbl_skin_page.pack(pady=(0, 14))

        ctk.CTkButton(box, text="Wybierz plik PNG", width=200, height=38, font=("Consolas", 13, "bold"), fg_color="#2ecc71", text_color="#07120c", hover_color="#25b863", command=self._on_pick_skin).pack(pady=6)

    def _build_settings(self, parent):
        box = ctk.CTkFrame(parent, fg_color="#0e1f18", border_color="#1d4433", border_width=1, corner_radius=12)
        box.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(box, text="USTAWIENIA LAUNCHERA", font=("Consolas", 16, "bold"), text_color="#2ecc71").pack(pady=(24, 14))

        self.lbl_ram = ctk.CTkLabel(box, text=f"Alokacja pamięci RAM dla Javy: {self.ram} GB", font=("Consolas", 13), text_color="white")
        self.lbl_ram.pack(pady=(6, 6))

        slider = ctk.CTkSlider(box, from_=1, to=16, number_of_steps=15, width=340, progress_color="#2ecc71", button_color="#2ecc71", command=self._on_ram)
        slider.set(self.ram)
        slider.pack(pady=6)

        ctk.CTkLabel(box, text=f"Katalog roboczy: {self.mc_dir}", font=("Consolas", 10), text_color="#8aa899", wraplength=540).pack(pady=(22, 6))

    def _on_ram(self, val):
        self.ram = int(round(float(val)))
        self.lbl_ram.configure(text=f"Alokacja pamięci RAM dla Javy: {self.ram} GB")
        self.box_ram.lbl_v.configure(text=f"{self.ram} GB")
        self._write_cfg()

    def _draw_scene(self):
        self.cvs.delete("all")
        self.cvs.create_rectangle(0, 0, 480, 290, fill="#081510", outline="")
        self.cvs.create_rectangle(0, 290, 480, 400, fill="#0d2419", outline="")
        self.cvs.create_line(0, 290, 480, 290, fill="#2ecc71", width=2)

        for x0, y0, x1, y1 in [(35, 190, 125, 290), (355, 165, 445, 290)]:
            self.cvs.create_rectangle(x0, y0, x1, y1, fill="#0f291e", outline="#1d4d38")

        preview_pil = make_skin_preview(self.skin_img)
        self._scene_photo = ctk.CTkImage(light_image=preview_pil, dark_image=preview_pil, size=(180, 260))
        self.cvs.create_image(240, 195, image=self._scene_photo._dark_image)

    def _init_sparks(self):
        self.sparks.clear()
        for _ in range(16):
            sx, sy = random.randint(10, 470), random.randint(10, 390)
            sz, spd = random.choice([3, 4]), random.uniform(0.7, 1.5)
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

    def _on_pick_skin(self):
        picked = filedialog.askopenfilename(title="Wybierz skin", filetypes=[("PNG", "*.png")])
        if not picked:
            return
        try:
            out_file = os.path.join(self.skin_dir, "skin.png")
            shutil.copy2(picked, out_file)
            self.skin_img, self.skin_title = out_file, os.path.basename(picked)
            self.lbl_skin_page.configure(text=f"Wybrany skin: {self.skin_title}", text_color="#2ecc71")
            self.lbl_skin_home.configure(text=f"Skin: {self.skin_title} | Offline")
            self._draw_scene()
            self._init_sparks()
            self._write_cfg()
        except Exception as err:
            self.lbl_skin_page.configure(text=f"Błąd: {err}", text_color="#ff5555")

    def _on_add_srv(self):
        addr = self.ed_srv.get().strip()
        if not addr:
            self.lbl_srv.configure(text="Wpisz adres serwera.", text_color="#f39c12")
            return
        if save_srv(self.mc_dir, addr):
            self.ed_srv.delete(0, "end")
            self.lbl_srv.configure(text=f"Dodano: {addr}", text_color="#2ecc71")
        else:
            self.lbl_srv.configure(text=f"Już zapisany: {addr}", text_color="#f39c12")

    def _mod_total(self) -> int:
        try:
            return len([x for x in os.listdir(self.mod_dir) if x.endswith(".jar")])
        except Exception:
            return 0

    def _sync_mods(self):
        for child in self.list_mods.winfo_children():
            child.destroy()
        jars = sorted([x for x in os.listdir(self.mod_dir) if x.endswith(".jar")])
        self.box_mod.lbl_v.configure(text=f"{len(jars)} MODY")
        if not jars:
            ctk.CTkLabel(self.list_mods, text="Brak modów (.jar)", font=("Consolas", 11), text_color="#8aa899").pack(pady=10)
            return
        for fname in jars:
            row = ctk.CTkFrame(self.list_mods, fg_color="#08100d", corner_radius=8)
            row.pack(fill="x", padx=6, pady=3)
            ctk.CTkLabel(row, text=fname[:24], font=("Consolas", 11), text_color="#c6d9cf", anchor="w").pack(side="left", padx=8, pady=5)
            ctk.CTkButton(row, text="X", width=34, height=24, font=("Consolas", 10, "bold"), fg_color="#5c1d1d", hover_color="#7d2626", command=lambda n=fname: self._rm_mod(n)).pack(side="right", padx=6, pady=4)

    def _rm_mod(self, fname: str):
        try:
            os.remove(os.path.join(self.mod_dir, fname))
        except Exception:
            pass
        self._sync_mods()

    def _on_mod_search(self):
        query = self.ed_mod.get().strip()
        if not query:
            self.lbl_mod.configure(text="Wpisz nazwę moda.", text_color="#ff5555")
            return
        self.btn_mod.configure(state="disabled")
        self.lbl_mod.configure(text=f"Szukam: {query}...", text_color="#2ecc71")
        threading.Thread(target=self._bg_mod_search, args=(query,), daemon=True).start()

    def _bg_mod_search(self, query: str):
        ver, ldr = self.dd_ver.get(), self.dd_ldr.get().lower()
        facets = [["project_type:mod"]]
        if ver and ver != "Ładowanie...":
            facets.append([f"versions:{ver}"])
        if ldr in ["fabric", "forge", "neoforge"]:
            facets.append([f"categories:{ldr}"])
        qs = urllib.parse.urlencode({"query": query, "limit": 10, "facets": json.dumps(facets)})
        try:
            hits = http_json(f"{MR_API}/search?{qs}").get("hits", [])
            self.after(0, lambda h=hits: self._show_hits(h))
        except Exception as err:
            self.after(0, lambda e=str(err): self.lbl_mod.configure(text=e[:90], text_color="#ff5555"))
        finally:
            self.after(0, lambda: self.btn_mod.configure(state="normal"))

    def _show_hits(self, hits: list):
        for child in self.list_hits.winfo_children():
            child.destroy()
        if not hits:
            self.lbl_mod.configure(text="Brak modów pod ten loader/wersję.", text_color="#f39c12")
            return
        self.lbl_mod.configure(text=f"Wyniki: {len(hits)}", text_color="#2ecc71")
        for item in hits:
            card = ctk.CTkFrame(self.list_hits, fg_color="#08100d", corner_radius=10)
            card.pack(fill="x", padx=6, pady=4)
            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(side="left", fill="both", expand=True, padx=10, pady=6)
            title, desc, pid = item.get("title", "Mod"), (item.get("description", "") or "")[:85], item.get("project_id", "")
            ctk.CTkLabel(info, text=title, font=("Consolas", 13, "bold"), text_color="#2ecc71", anchor="w").pack(fill="x")
            ctk.CTkLabel(info, text=desc, font=("Consolas", 10), text_color="#9bb8aa", anchor="w").pack(fill="x")
            ctk.CTkButton(card, text="Pobierz", width=90, height=32, font=("Consolas", 12, "bold"), fg_color="#2ecc71", text_color="#07120c", hover_color="#25b863", command=lambda p=pid, t=title: self._on_dl_mod(p, t)).pack(side="right", padx=10, pady=6)

    def _on_dl_mod(self, pid: str, title: str):
        if self.dd_ldr.get() == "Vanilla":
            self.lbl_mod.configure(text="Zmień loader z Vanilla na Fabric/Forge/NeoForge.", text_color="#f39c12")
        self.lbl_mod.configure(text=f"Pobieranie: {title}...", text_color="#2ecc71")
        threading.Thread(target=self._bg_dl_mod, args=(pid, title), daemon=True).start()

    def _bg_dl_mod(self, pid: str, title: str):
        ver, ldr = self.dd_ver.get(), self.dd_ldr.get().lower()
        params = {}
        if ver and ver != "Ładowanie...":
            params["game_versions"] = json.dumps([ver])
        if ldr in ["fabric", "forge", "neoforge"]:
            params["loaders"] = json.dumps([ldr])
        url = f"{MR_API}/project/{pid}/version?{urllib.parse.urlencode(params)}"
        try:
            vers = http_json(url)
            if not vers:
                self.after(0, lambda: self.lbl_mod.configure(text=f"Brak pliku {title}.", text_color="#ff5555"))
                return
            files = vers[0].get("files", [])
            chosen = next((f for f in files if f.get("primary")), files[0])
            fname, dest = chosen["filename"], os.path.join(self.mod_dir, chosen["filename"])
            req = urllib.request.Request(chosen["url"], headers={"User-Agent": MR_UA})
            with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as out:
                shutil.copyfileobj(resp, out)
            self.after(0, self._sync_mods)
            self.after(0, lambda n=fname: self.lbl_mod.configure(text=f"Pobrano: {n}", text_color="#2ecc71"))
        except Exception as err:
            self.after(0, lambda e=str(err): self.lbl_mod.configure(text=e[:90], text_color="#ff5555"))

    def _has_ver(self, ver: str) -> bool:
        if not ver or ver == "Ładowanie...":
            return False
        folder = os.path.join(self.mc_dir, "versions", ver)
        return os.path.isfile(os.path.join(folder, f"{ver}.jar")) and os.path.isfile(os.path.join(folder, f"{ver}.json"))

    def _refresh_ver(self, ver: str):
        if not ver or ver == "Ładowanie...":
            self.lbl_ver.configure(text="Wersja: ładowanie...", text_color="#8aa899")
        elif self._has_ver(ver):
            self.lbl_ver.configure(text=f"Wersja {ver}: pobrana", text_color="#2ecc71")
        else:
            self.lbl_ver.configure(text=f"Wersja {ver}: do pobrania", text_color="#f39c12")

    def _on_ver(self, ver: str):
        self._refresh_ver(ver)
        self._write_cfg()

    def _apply_vers(self, items: list):
        self.dd_ver.configure(values=items)
        chosen = self.ver_pref if self.ver_pref in items else items[0]
        self.dd_ver.set(chosen)
        self._refresh_ver(chosen)

    def _bg_versions(self):
        for _ in range(3):
            try:
                rels = [v["id"] for v in minecraft_launcher_lib.utils.get_version_list() if v["type"] == "release"]
                if rels:
                    self.after(0, lambda r=rels[:35]: self._apply_vers(r))
                    return
            except Exception:
                time.sleep(1)
        self.after(0, lambda f=FALLBACK_VERS: self._apply_vers(f))

    def _install_loader(self, ver: str, ldr: str, cb: dict) -> str:
        if ldr == "Vanilla":
            minecraft_launcher_lib.install.install_minecraft_version(ver, self.mc_dir, callback=cb)
            return ver
        if ldr == "Fabric":
            minecraft_launcher_lib.fabric.install_fabric(ver, self.mc_dir, callback=cb)
            for item in minecraft_launcher_lib.utils.get_installed_versions(self.mc_dir):
                if "fabric-loader" in item["id"] and ver in item["id"]:
                    return item["id"]
            raise RuntimeError(f"Brak profilu Fabric dla {ver}")
        if ldr == "Forge":
            fv = minecraft_launcher_lib.forge.find_forge_version(ver)
            if not fv:
                raise RuntimeError(f"Brak Forge dla {ver}")
            minecraft_launcher_lib.forge.install_forge_version(fv, self.mc_dir, callback=cb)
            for item in minecraft_launcher_lib.utils.get_installed_versions(self.mc_dir):
                if "forge" in item["id"].lower() and ver in item["id"]:
                    return item["id"]
            return fv
        if ldr == "NeoForge":
            neo = getattr(minecraft_launcher_lib, "neoforge", None)
            if neo is None:
                raise RuntimeError("Brak obsługi NeoForge.")
            prefix = ver[2:] if ver.startswith("1.") else ver
            matches = [v for v in neo.get_all_neoforge_versions() if v.startswith(prefix)]
            if not matches:
                raise RuntimeError(f"Brak NeoForge dla {ver}")
            neo.install_neoforge_version(matches[0], self.mc_dir, callback=cb)
            for item in minecraft_launcher_lib.utils.get_installed_versions(self.mc_dir):
                if "neoforge" in item["id"].lower() and matches[0] in item["id"]:
                    return item["id"]
            return f"neoforge-{matches[0]}"
        return ver

    def _on_play(self):
        nick = self.ed_nick.get().strip()
        if not nick:
            self.lbl_run.configure(text="Wpisz nick.", text_color="#ff5555")
            return
        self._write_cfg()
        self.btn_play.configure(state="disabled")
        threading.Thread(target=self._bg_play, args=(nick,), daemon=True).start()

    def _bg_play(self, nick: str):
        ver, ldr, max_steps = self.dd_ver.get(), self.dd_ldr.get(), [1]
        set_txt = lambda msg: self.after(0, lambda m=msg: self.lbl_run.configure(text=m, text_color="white"))
        set_val = lambda val: self.after(0, lambda r=min(val / max_steps[0], 1.0): self.prog.set(r)) if max_steps[0] > 0 else None
        set_max = lambda num: max_steps.__setitem__(0, num)
        cb = {"setStatus": set_txt, "setProgress": set_val, "setMax": set_max}
        try:
            set_txt(f"[{ver} | {ldr}] Instalacja...")
            launch_id = self._install_loader(ver, ldr, cb)
            self.after(0, lambda v=ver: self._refresh_ver(v))
            uid = str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{nick}"))
            opts = {"username": nick, "uuid": uid, "token": "0", "jvmArguments": [f"-Xmx{self.ram}G", "-Xms1G", "-Dfile.encoding=UTF-8"]}
            set_txt(f"[{launch_id}] Start jako {nick}...")
            cmd = minecraft_launcher_lib.command.get_minecraft_command(launch_id, self.mc_dir, opts)
            if sys.platform == "win32":
                subprocess.Popen(cmd, cwd=self.mc_dir, creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP, close_fds=True)
            else:
                subprocess.Popen(cmd, cwd=self.mc_dir, start_new_session=True)
            set_txt(f"Uruchomiono {ver} ({ldr})!")
        except Exception as err:
            text = str(err)
            try:
                with open(self.err_file, "a", encoding="utf-8") as fh:
                    fh.write(text + "\n")
            except Exception:
                pass
            self.after(0, lambda m=text[:130]: self.lbl_run.configure(text=f"Błąd: {m}", text_color="#ff5555"))
        finally:
            self.after(0, lambda: self.btn_play.configure(state="normal"))


if __name__ == "__main__":
    EmeraldLauncher().mainloop()
