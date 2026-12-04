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

TITLE = "Emerald-Launcher"
MODRINTH_API = "https://api.modrinth.com/v2"
USER_AGENT = "EmeraldLauncher/1.0 (contact@emeraldlauncher.local)"


def get_asset(rel_path: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel_path)


def nbt_str(value: str) -> bytes:
    raw = value.encode("utf-8")
    return struct.pack(">H", len(raw)) + raw


def add_server_to_dat(mc_dir: str, name: str, ip: str) -> bool:
    dat_file = os.path.join(mc_dir, "servers.dat")
    if os.path.isfile(dat_file):
        try:
            with open(dat_file, "rb") as f:
                if ip.encode("utf-8") in f.read():
                    return False
        except OSError:
            pass

    entry = (
        b"\x01" + nbt_str("hideAddress") + b"\x00"
        + b"\x08" + nbt_str("ip") + nbt_str(ip)
        + b"\x08" + nbt_str("name") + nbt_str(name)
        + b"\x00"
    )
    srv_list = (
        b"\x09" + nbt_str("servers") + b"\x0a"
        + struct.pack(">i", 1) + entry
    )
    root = b"\x0a" + nbt_str("") + srv_list + b"\x00"

    with open(dat_file, "wb") as f:
        f.write(root)
    return True


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


class EmeraldLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(TITLE)
        self.geometry("980x610")
        self.resizable(False, False)
        self.configure(fg_color="#09100d")

        self.mc_dir = os.path.join(os.getenv("APPDATA"), ".EmeraldLauncherMC")
        self.skins_dir = os.path.join(self.mc_dir, "skins")
        self.mods_dir = os.path.join(self.mc_dir, "mods")
        self.cfg_file = os.path.join(self.mc_dir, "launcher_config.json")
        self.err_file = os.path.join(self.mc_dir, "launcher_error.log")

        os.makedirs(self.mc_dir, exist_ok=True)
        os.makedirs(self.skins_dir, exist_ok=True)
        os.makedirs(self.mods_dir, exist_ok=True)

        self._load_icon()

        self.cfg = self._load_cfg()
        self.ram_gb = int(self.cfg.get("ram", 4))
        self.saved_ver = self.cfg.get("version", "")
        self.saved_loader = self.cfg.get("loader", "Vanilla")
        self.skin_name = self.cfg.get("skin_name", "Domyślny")
        self.skin_path = self.cfg.get("skin_path", "")

        self.sparks = []
        self.tab_buttons = {}
        self.tab_frames = {}

        self._build_header()
        self._build_tabs()
        self._select_tab("Dom")

        self._init_sparks()
        self._animate_sparks()
        threading.Thread(target=self._load_versions_bg, daemon=True).start()

    def _load_icon(self):
        try:
            ico = get_asset("icon.ico")
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            pass

    def _load_cfg(self) -> dict:
        if os.path.isfile(self.cfg_file):
            try:
                with open(self.cfg_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_cfg(self):
        data = {
            "nick": self.nick_entry.get().strip(),
            "version": self.ver_menu.get(),
            "loader": self.loader_menu.get(),
            "ram": self.ram_gb,
            "skin_name": self.skin_name,
            "skin_path": self.skin_path,
        }
        try:
            with open(self.cfg_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _build_header(self):
        top = ctk.CTkFrame(
            self,
            height=58,
            fg_color="#0e1914",
            corner_radius=0,
            border_width=1,
            border_color="#1c382b",
        )
        top.pack(fill="x", side="top")
        top.pack_propagate(False)

        brand = ctk.CTkLabel(
            top,
            text="◆ EMERALD LAUNCHER",
            font=("Consolas", 18, "bold"),
            text_color="#2ecc71",
        )
        brand.pack(side="left", padx=20)

        nav = ctk.CTkFrame(top, fg_color="transparent")
        nav.pack(side="left", padx=12)

        tabs = ["Dom", "Przebieralnia", "Mody (Modrinth)", "Serwery", "Ustawienia"]
        for name in tabs:
            btn = ctk.CTkButton(
                nav,
                text=name,
                font=("Consolas", 12, "bold"),
                height=34,
                corner_radius=8,
                fg_color="transparent",
                hover_color="#172b22",
                text_color="#9bb8aa",
                command=lambda n=name: self._select_tab(n),
            )
            btn.pack(side="left", padx=4)
            self.tab_buttons[name] = btn

        badge = ctk.CTkLabel(
            top,
            text="NON-PREMIUM",
            font=("Consolas", 11, "bold"),
            text_color="#07120c",
            fg_color="#2ecc71",
            corner_radius=6,
            padx=10,
            pady=3,
        )
        badge.pack(side="right", padx=18)

    def _select_tab(self, name: str):
        for tab_name, frame in self.tab_frames.items():
            if tab_name == name:
                frame.pack(fill="both", expand=True, padx=18, pady=16)
            else:
                frame.pack_forget()

        for tab_name, btn in self.tab_buttons.items():
            if tab_name == name:
                btn.configure(fg_color="#1a3328", text_color="#2ecc71")
            else:
                btn.configure(fg_color="transparent", text_color="#9bb8aa")

        if name == "Mody (Modrinth)":
            self._refresh_installed_mods()

    def _build_tabs(self):
        self.content_holder = ctk.CTkFrame(self, fg_color="transparent")
        self.content_holder.pack(fill="both", expand=True)

        self.tab_frames["Dom"] = ctk.CTkFrame(self.content_holder, fg_color="transparent")
        self.tab_frames["Przebieralnia"] = ctk.CTkFrame(self.content_holder, fg_color="transparent")
        self.tab_frames["Mody (Modrinth)"] = ctk.CTkFrame(self.content_holder, fg_color="transparent")
        self.tab_frames["Serwery"] = ctk.CTkFrame(self.content_holder, fg_color="transparent")
        self.tab_frames["Ustawienia"] = ctk.CTkFrame(self.content_holder, fg_color="transparent")

        self._build_home_tab(self.tab_frames["Dom"])
        self._build_wardrobe_tab(self.tab_frames["Przebieralnia"])
        self._build_mods_tab(self.tab_frames["Mody (Modrinth)"])
        self._build_servers_tab(self.tab_frames["Serwery"])
        self._build_settings_tab(self.tab_frames["Ustawienia"])

    def _build_home_tab(self, parent):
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

        self.stage_canvas = ctk.CTkCanvas(
            left,
            width=480,
            height=410,
            bg="#08100d",
            highlightthickness=1,
            highlightbackground="#1e3b2e",
        )
        self.stage_canvas.pack(pady=(16, 10))
        self._draw_pixel_stage()

        info_bar = ctk.CTkFrame(left, fg_color="#14261e", corner_radius=10)
        info_bar.pack(fill="x", padx=20, pady=(0, 14))
        self.home_skin_banner = ctk.CTkLabel(
            info_bar,
            text=f"Aktywny skin: {self.skin_name}  •  Tryb: Offline",
            font=("Consolas", 12),
            text_color="#b4dec8",
        )
        self.home_skin_banner.pack(pady=10)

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
            text="CENTRUM STARTU",
            font=("Consolas", 20, "bold"),
            text_color="#ffffff",
        ).pack(pady=(18, 10))

        self.nick_entry = ctk.CTkEntry(
            right,
            placeholder_text="Wpisz swój nick...",
            font=("Consolas", 13),
            width=344,
            height=38,
            fg_color="#08100d",
            border_color="#234737",
        )
        self.nick_entry.pack(pady=(0, 10))
        if self.cfg.get("nick"):
            self.nick_entry.insert(0, self.cfg["nick"])

        row_vl = ctk.CTkFrame(right, fg_color="transparent")
        row_vl.pack(fill="x", padx=28, pady=(0, 4))

        self.ver_menu = ctk.CTkOptionMenu(
            row_vl,
            values=["Ładowanie..."],
            font=("Consolas", 13, "bold"),
            width=186,
            height=38,
            fg_color="#17693a",
            button_color="#12522d",
            button_hover_color="#0d3d21",
            command=self._on_ver_change,
        )
        self.ver_menu.pack(side="left", padx=(0, 8))

        self.loader_menu = ctk.CTkOptionMenu(
            row_vl,
            values=["Vanilla", "Fabric", "Forge", "NeoForge"],
            font=("Consolas", 13, "bold"),
            width=150,
            height=38,
            fg_color="#193327",
            button_color="#12261d",
            button_hover_color="#0c1a14",
            command=self._on_loader_change,
        )
        if self.saved_loader in ["Vanilla", "Fabric", "Forge", "NeoForge"]:
            self.loader_menu.set(self.saved_loader)
        self.loader_menu.pack(side="right")

        self.ver_state_lbl = ctk.CTkLabel(
            right,
            text="Status wersji: sprawdzanie...",
            font=("Consolas", 11),
            text_color="#8aa899",
        )
        self.ver_state_lbl.pack(pady=(4, 10))

        self.loader_hint_lbl = ctk.CTkLabel(
            right,
            text=self._get_loader_hint(self.loader_menu.get()),
            font=("Consolas", 11),
            text_color="#7fc9a3",
            wraplength=340,
        )
        self.loader_hint_lbl.pack(pady=(0, 12))

        self.play_btn = ctk.CTkButton(
            right,
            text="▶  GRAJ TERAZ",
            font=("Consolas", 18, "bold"),
            width=344,
            height=52,
            corner_radius=12,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self._start_launch,
        )
        self.play_btn.pack(pady=(4, 8))

        self.status_lbl = ctk.CTkLabel(
            right,
            text="Gotowy do uruchomienia",
            font=("Consolas", 11),
            text_color="#c6d9cf",
            wraplength=344,
        )
        self.status_lbl.pack(pady=(4, 4))

        self.progress = ctk.CTkProgressBar(right, width=344, progress_color="#2ecc71")
        self.progress.set(0)
        self.progress.pack(pady=(2, 14))

        cards = ctk.CTkFrame(right, fg_color="transparent")
        cards.pack(fill="x", padx=28, pady=(4, 12))

        self.card_ram = self._make_stat_card(cards, f"{self.ram_gb} GB", "PAMIĘĆ RAM")
        self.card_ram.pack(side="left", expand=True, padx=(0, 5))

        self.card_loader = self._make_stat_card(cards, self.loader_menu.get().upper(), "SILNIK")
        self.card_loader.pack(side="left", expand=True, padx=5)

        self.card_mods = self._make_stat_card(cards, f"{self._count_mods()} MODY", "FOLDER MODS")
        self.card_mods.pack(side="left", expand=True, padx=(5, 0))

    def _build_wardrobe_tab(self, parent):
        box = ctk.CTkFrame(
            parent,
            fg_color="#0f1b16",
            corner_radius=16,
            border_width=1,
            border_color="#1e3b2e",
        )
        box.pack(fill="both", expand=True)

        ctk.CTkLabel(
            box,
            text="PRZEBIERALNIA SKINA (.PNG)",
            font=("Consolas", 20, "bold"),
            text_color="#2ecc71",
        ).pack(pady=(22, 6))

        ctk.CTkLabel(
            box,
            text="Wybierz plik skina 64x64 lub 64x32 PNG. Podgląd postaci na ekranie głównym odświeży się automatycznie.",
            font=("Consolas", 12),
            text_color="#9bb8aa",
        ).pack(pady=(0, 18))

        self.wardrobe_status = ctk.CTkLabel(
            box,
            text=f"Aktualny plik: {self.skin_name}",
            font=("Consolas", 14, "bold"),
            text_color="#ffffff",
        )
        self.wardrobe_status.pack(pady=(8, 16))

        ctk.CTkButton(
            box,
            text="Wybierz plik skina (.png)",
            font=("Consolas", 14, "bold"),
            width=260,
            height=44,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self._choose_skin,
        ).pack(pady=8)

    def _build_mods_tab(self, parent):
        top_bar = ctk.CTkFrame(
            parent,
            fg_color="#0f1b16",
            corner_radius=14,
            border_width=1,
            border_color="#1e3b2e",
        )
        top_bar.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            top_bar,
            text="MODRINTH — POBIERANIE MODÓW",
            font=("Consolas", 16, "bold"),
            text_color="#2ecc71",
        ).pack(anchor="w", padx=18, pady=(12, 6))

        search_row = ctk.CTkFrame(top_bar, fg_color="transparent")
        search_row.pack(fill="x", padx=18, pady=(0, 12))

        self.mod_query = ctk.CTkEntry(
            search_row,
            placeholder_text="Wpisz nazwę moda (np. Sodium, JEI, Iris, JourneyMap)...",
            font=("Consolas", 13),
            height=38,
            fg_color="#08100d",
            border_color="#234737",
        )
        self.mod_query.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.mod_search_btn = ctk.CTkButton(
            search_row,
            text="Szukaj w Modrinth",
            font=("Consolas", 13, "bold"),
            width=180,
            height=38,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self._search_modrinth_thread,
        )
        self.mod_search_btn.pack(side="right")

        self.mod_info_lbl = ctk.CTkLabel(
            top_bar,
            text="Pamiętaj: na Vanilla mody nie działają — wybierz Fabric, Forge lub NeoForge na ekranie Dom.",
            font=("Consolas", 11),
            text_color="#f39c12",
        )
        self.mod_info_lbl.pack(anchor="w", padx=18, pady=(0, 10))

        split = ctk.CTkFrame(parent, fg_color="transparent")
        split.pack(fill="both", expand=True)

        self.mod_results_scroll = ctk.CTkScrollableFrame(
            split,
            width=600,
            fg_color="#0f1b16",
            corner_radius=14,
            border_width=1,
            border_color="#1e3b2e",
            label_text="Wyniki wyszukiwania Modrinth",
            label_font=("Consolas", 13, "bold"),
        )
        self.mod_results_scroll.pack(side="left", fill="both", expand=True, padx=(0, 12))

        self.installed_mods_scroll = ctk.CTkScrollableFrame(
            split,
            width=310,
            fg_color="#0f1b16",
            corner_radius=14,
            border_width=1,
            border_color="#1e3b2e",
            label_text="Zainstalowane w folderze mods",
            label_font=("Consolas", 13, "bold"),
        )
        self.installed_mods_scroll.pack(side="right", fill="both")

    def _build_servers_tab(self, parent):
        box = ctk.CTkFrame(
            parent,
            fg_color="#0f1b16",
            corner_radius=16,
            border_width=1,
            border_color="#1e3b2e",
        )
        box.pack(fill="both", expand=True)

        ctk.CTkLabel(
            box,
            text="LISTA SERWERÓW (SERVERS.DAT)",
            font=("Consolas", 20, "bold"),
            text_color="#2ecc71",
        ).pack(pady=(22, 8))

        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(pady=10)

        self.srv_entry = ctk.CTkEntry(
            row,
            placeholder_text="np. mc.hypixel.net lub własne IP...",
            font=("Consolas", 13),
            width=360,
            height=40,
            fg_color="#08100d",
            border_color="#234737",
        )
        self.srv_entry.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            row,
            text="Dodaj do gry",
            font=("Consolas", 13, "bold"),
            width=150,
            height=40,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self._handle_add_server,
        ).pack(side="right")

        self.srv_status = ctk.CTkLabel(
            box,
            text="Wpisz adres serwera, aby dopisać go bezpośrednio do listy Multiplayer.",
            font=("Consolas", 12),
            text_color="#9bb8aa",
        )
        self.srv_status.pack(pady=12)

    def _build_settings_tab(self, parent):
        box = ctk.CTkFrame(
            parent,
            fg_color="#0f1b16",
            corner_radius=16,
            border_width=1,
            border_color="#1e3b2e",
        )
        box.pack(fill="both", expand=True)

        ctk.CTkLabel(
            box,
            text="USTAWIENIA PAMIĘCI I FOLDERÓW",
            font=("Consolas", 20, "bold"),
            text_color="#2ecc71",
        ).pack(pady=(22, 12))

        self.ram_lbl = ctk.CTkLabel(
            box,
            text=f"Przydzielony RAM dla Javy: {self.ram_gb} GB",
            font=("Consolas", 15, "bold"),
            text_color="#ffffff",
        )
        self.ram_lbl.pack(pady=(10, 6))

        self.ram_slider = ctk.CTkSlider(
            box,
            from_=2,
            to=16,
            number_of_steps=14,
            width=420,
            progress_color="#2ecc71",
            button_color="#27ae60",
            button_hover_color="#1e8449",
            command=self._on_ram_slide,
        )
        self.ram_slider.set(self.ram_gb)
        self.ram_slider.pack(pady=(4, 14))

        ctk.CTkLabel(
            box,
            text=f"Katalog gry: {self.mc_dir}",
            font=("Consolas", 12),
            text_color="#8aa899",
        ).pack(pady=6)

    def _make_stat_card(self, parent, val_txt: str, label_txt: str):
        card = ctk.CTkFrame(
            parent,
            fg_color="#08100d",
            corner_radius=10,
            border_width=1,
            border_color="#1e3b2e",
        )
        v = ctk.CTkLabel(card, text=val_txt, font=("Consolas", 11, "bold"), text_color="#2ecc71")
        v.pack(pady=(6, 0))
        ctk.CTkLabel(card, text=label_txt, font=("Consolas", 9), text_color="#7b9488").pack(pady=(0, 6))
        card.val_lbl = v
        return card

    def _get_loader_hint(self, loader: str) -> str:
        if loader == "Vanilla":
            return "Tryb Vanilla: czysta gra bez modów (najszybszy start)."
        return f"Tryb {loader}: automatyczna instalacja loadera + obsługa modów z folderu mods."

    def _on_loader_change(self, loader: str):
        self.loader_hint_lbl.configure(text=self._get_loader_hint(loader))
        self.card_loader.val_lbl.configure(text=loader.upper())
        self._save_cfg()

    def _on_ram_slide(self, raw):
        self.ram_gb = int(raw)
        self.ram_lbl.configure(text=f"Przydzielony RAM dla Ja
