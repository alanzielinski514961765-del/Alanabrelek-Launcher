import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
import uuid
from tkinter import filedialog

import customtkinter as ctk
import minecraft_launcher_lib

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")

APP_TITLE = "Emerald-Launcher"


def resource_path(relative_path: str) -> str:
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def _nbt_string(value: str) -> bytes:
    encoded = value.encode("utf-8")
    return struct.pack(">H", len(encoded)) + encoded


def _nbt_byte(tag_name: str, value: int) -> bytes:
    return b"\x01" + _nbt_string(tag_name) + struct.pack(">b", value)


def _nbt_str_tag(tag_name: str, value: str) -> bytes:
    return b"\x08" + _nbt_string(tag_name) + _nbt_string(value)


def add_server_to_servers_dat(mc_dir: str, name: str, ip: str) -> bool:
    dat_path = os.path.join(mc_dir, "servers.dat")

    if os.path.isfile(dat_path):
        try:
            with open(dat_path, "rb") as f:
                raw = f.read()
            if ip.encode("utf-8") in raw:
                return False
        except Exception:
            pass

    entry_payload = (
        _nbt_byte("hideAddress", 0)
        + _nbt_str_tag("ip", ip)
        + _nbt_str_tag("name", name)
        + b"\x00"
    )
    list_header = (
        b"\x09"
        + _nbt_string("servers")
        + b"\x0a"
        + struct.pack(">i", 1)
        + entry_payload
    )
    root_nbt = (
        b"\x0a"
        + _nbt_string("")
        + list_header
        + b"\x00"
    )

    with open(dat_path, "wb") as f:
        f.write(root_nbt)
    return True


class EmeraldLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title(APP_TITLE)
        self.geometry("900x560")
        self.resizable(False, False)
        self.configure(fg_color="#0b120f")

        try:
            icon_file = resource_path("icon.ico")
            if os.path.exists(icon_file):
                self.iconbitmap(icon_file)
        except Exception:
            pass

        self.mc_dir = os.path.join(os.getenv("APPDATA"), ".EmeraldLauncherMC")
        os.makedirs(self.mc_dir, exist_ok=True)
        self.skins_dir = os.path.join(self.mc_dir, "skins")
        os.makedirs(self.skins_dir, exist_ok=True)

        self.log_file = os.path.join(self.mc_dir, "launcher_error.log")
        self.config_file = os.path.join(self.mc_dir, "launcher_config.json")

        self.config_data = self._load_config()
        self.ram_value = int(self.config_data.get("ram", 4))
        self.saved_version = self.config_data.get("version", "")
        self.skin_name = self.config_data.get("skin_name", "Domyślny")

        self._build_ui()
        threading.Thread(target=self.load_versions, daemon=True).start()

    def _load_config(self) -> dict:
        if os.path.isfile(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_config(self):
        try:
            data = {
                "nick": self.nick_entry.get().strip(),
                "version": self.version_menu.get(),
                "ram": self.ram_value,
                "skin_name": self.skin_name,
                "skin_path": self.config_data.get("skin_path", ""),
            }
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _build_ui(self):
        self.main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_frame.pack(fill="both", expand=True, padx=18, pady=18)

        self.left_panel = ctk.CTkFrame(
            self.main_frame,
            width=470,
            fg_color="#121f19",
            corner_radius=16,
            border_width=1,
            border_color="#214032",
        )
        self.left_panel.pack(side="left", fill="both", expand=True, padx=(0, 14))
        self.left_panel.pack_propagate(False)

        self.brand_label = ctk.CTkLabel(
            self.left_panel,
            text="EMERALD LAUNCHER",
            font=("Segoe UI", 22, "bold"),
            text_color="#2ecc71",
        )
        self.brand_label.pack(pady=(18, 2))

        self.sub_label = ctk.CTkLabel(
            self.left_panel,
            text="Non-Premium • Profil lokalny",
            font=("Segoe UI", 12),
            text_color="#8aa899",
        )
        self.sub_label.pack(pady=(0, 10))

        self.preview_canvas = ctk.CTkCanvas(
            self.left_panel,
            width=416,
            height=300,
            bg="#09110d",
            highlightthickness=1,
            highlightbackground="#1e3b2e",
        )
        self.preview_canvas.pack(pady=4)
        self._draw_character_preview()

        self.banner_frame = ctk.CTkFrame(
            self.left_panel, fg_color="#172921", corner_radius=12
        )
        self.banner_frame.pack(fill="x", padx=24, pady=(12, 16))

        self.banner_label = ctk.CTkLabel(
            self.banner_frame,
            text="Serwery offline działają normalnie • Realms wymaga konta premium",
            font=("Segoe UI", 12),
            text_color="#b4dec8",
            wraplength=390,
        )
        self.banner_label.pack(padx=12, pady=10)

        self.right_panel = ctk.CTkFrame(
            self.main_frame,
            width=376,
            fg_color="#121f19",
            corner_radius=16,
            border_width=1,
            border_color="#214032",
        )
        self.right_panel.pack(side="right", fill="both")
        self.right_panel.pack_propagate(False)

        self.right_title = ctk.CTkLabel(
            self.right_panel,
            text="ZAGRAJ",
            font=("Segoe UI", 23, "bold"),
            text_color="#ffffff",
        )
        self.right_title.pack(pady=(16, 8))

        self.nick_entry = ctk.CTkEntry(
            self.right_panel,
            placeholder_text="Twój nick w grze...",
            font=("Segoe UI", 13),
            width=324,
            height=36,
            fg_color="#09110d",
            border_color="#254a39",
        )
        self.nick_entry.pack(pady=4)
        if self.config_data.get("nick"):
            self.nick_entry.insert(0, self.config_data["nick"])

        self.versions = ["Ładowanie wersji..."]
        self.version_menu = ctk.CTkOptionMenu(
            self.right_panel,
            values=self.versions,
            font=("Segoe UI", 13, "bold"),
            width=324,
            height=36,
            fg_color="#1b7a43",
            button_color="#145c32",
            button_hover_color="#0f4726",
            command=self.on_version_change,
        )
        self.version_menu.pack(pady=(6, 2))

        self.version_state_label = ctk.CTkLabel(
            self.right_panel,
            text="Status wersji: sprawdzanie...",
            font=("Segoe UI", 11),
            text_color="#8aa899",
            wraplength=324,
        )
        self.version_state_label.pack(pady=(0, 6))

        self.ram_label = ctk.CTkLabel(
            self.right_panel,
            text=f"RAM: {self.ram_value} GB",
            font=("Segoe UI", 12, "bold"),
        )
        self.ram_label.pack(pady=(0, 2))

        self.ram_slider = ctk.CTkSlider(
            self.right_panel,
            from_=2,
            to=16,
            number_of_steps=14,
            width=324,
            progress_color="#2ecc71",
            button_color="#27ae60",
            button_hover_color="#1e8449",
            command=self.update_ram_label,
        )
        self.ram_slider.set(self.ram_value)
        self.ram_slider.pack(pady=(2, 8))

        skin_row = ctk.CTkFrame(self.right_panel, fg_color="transparent")
        skin_row.pack(fill="x", padx=26, pady=(0, 8))

        self.skin_btn = ctk.CTkButton(
            skin_row,
            text="Skin (.png)",
            font=("Segoe UI", 12, "bold"),
            width=110,
            height=32,
            fg_color="#192e25",
            hover_color="#223e32",
            border_width=1,
            border_color="#2ecc71",
            command=self.choose_skin,
        )
        self.skin_btn.pack(side="left")

        self.skin_label = ctk.CTkLabel(
            skin_row,
            text=f"Skin: {self.skin_name}",
            font=("Segoe UI", 11),
            text_color="#b4dec8",
            anchor="w",
        )
        self.skin_label.pack(side="left", padx=(10, 0), fill="x", expand=True)

        srv_row = ctk.CTkFrame(self.right_panel, fg_color="transparent")
        srv_row.pack(fill="x", padx=26, pady=(0, 10))

        self.server_entry = ctk.CTkEntry(
            srv_row,
            placeholder_text="Adres serwera...",
            font=("Segoe UI", 12),
            width=204,
            height=32,
            fg_color="#09110d",
            border_color="#254a39",
        )
        self.server_entry.pack(side="left", padx=(0, 8))

        self.server_btn = ctk.CTkButton(
            srv_row,
            text="Dodaj",
            font=("Segoe UI", 12, "bold"),
            width=112,
            height=32,
            fg_color="#192e25",
            hover_color="#223e32",
            border_width=1,
            border_color="#2ecc71",
            command=self.handle_add_server,
        )
        self.server_btn.pack(side="right")

        self.play_button = ctk.CTkButton(
            self.right_panel,
            text="GRAJ",
            font=("Segoe UI", 18, "bold"),
            width=324,
            height=46,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self.start_launch_thread,
        )
        self.play_button.pack(pady=(2, 6))

        self.status_label = ctk.CTkLabel(
            self.right_panel,
            text="Gotowy do gry",
            font=("Segoe UI", 11),
            text_color="#b5c7be",
            wraplength=324,
        )
        self.status_label.pack(pady=(2, 2))

        self.progress_bar = ctk.CTkProgressBar(
            self.right_panel, width=324, progress_color="#2ecc71"
        )
        self.progress_bar.set(0)
        self.progress_bar.pack(pady=(2, 10))

        self.cards_frame = ctk.CTkFrame(self.right_panel, fg_color="transparent")
        self.cards_frame.pack(fill="x", padx=26, pady=(0, 10))

        self.card_ram = self._make_mini_card(
            self.cards_frame, f"{self.ram_value} GB", "RAM"
        )
        self.card_ram.pack(side="left", expand=True, padx=(0, 5))

        self.card_mode = self._make_mini_card(
            self.cards_frame, "OFFLINE", "TRYB"
        )
        self.card_mode.pack(side="left", expand=True, padx=5)

        self.card_srv = self._make_mini_card(
            self.cards_frame, "MULTIPLAYER", "LISTA"
        )
        self.card_srv.pack(side="left", expand=True, padx=(5, 0))

    def _make_mini_card(self, parent, top_text: str, bottom_text: str):
        frame = ctk.CTkFrame(
            parent,
            fg_color="#09110d",
            corner_radius=8,
            border_width=1,
            border_color="#214032",
        )
        lbl_top = ctk.CTkLabel(
            frame,
            text=top_text,
            font=("Segoe UI", 10, "bold"),
            text_color="#2ecc71",
        )
        lbl_top.pack(pady=(5, 0))
        lbl_bot = ctk.CTkLabel(
            frame,
            text=bottom_text,
            font=("Segoe UI", 9),
            text_color="#7b9488",
        )
        lbl_bot.pack(pady=(0, 5))
        frame.top_label = lbl_top
        return frame

    def _draw_character_preview(self):
        c = self.preview_canvas
        c.delete("all")
        c.create_rectangle(0, 0, 416, 220, fill="#09140f", outline="")
        c.create_rectangle(0, 220, 416, 300, fill="#11241b", outline="")
        c.create_line(0, 220, 416, 220, fill="#2ecc71", width=2)

        cx = 208
        c.create_rectangle(
            cx - 28, 48, cx + 28, 104, fill="#2ecc71", outline="#a8f5c8", width=2
        )
        c.create_rectangle(cx - 18, 70, cx - 6, 80, fill="#09140f", outline="")
        c.create_rectangle(cx + 6, 70, cx + 18, 80, fill="#09140f", outline="")
        c.create_rectangle(
            cx - 32, 106, cx + 32, 182, fill="#198754", outline="#2ecc71", width=2
        )
        c.create_rectangle(
            cx - 56, 108, cx - 34, 176, fill="#25b863", outline="#11241b", width=1
        )
        c.create_rectangle(
            cx + 34, 108, cx + 56, 176, fill="#25b863", outline="#11241b", width=1
        )
        c.create_rectangle(
            cx - 30, 184, cx - 2, 250, fill="#0f1f18", outline="#2ecc71", width=1
        )
        c.create_rectangle(
            cx + 2, 184, cx + 30, 250, fill="#0f1f18", outline="#2ecc71", width=1
        )

    def choose_skin(self):
        file_path = filedialog.askopenfilename(
            title="Wybierz plik skina (.png)",
            filetypes=[("Plik PNG", "*.png")],
        )
        if not file_path:
            return

        try:
            target_skin = os.path.join(self.skins_dir, "skin.png")
            shutil.copy2(file_path, target_skin)
            self.skin_name = os.path.basename(file_path)
            self.config_data["skin_path"] = target_skin
            self.config_data["skin_name"] = self.skin_name
            self.skin_label.configure(text=f"Skin: {self.skin_name}")
            self._save_config()
            self.status_label.configure(
                text=f"Zapisano skin: {self.skin_name}",
                text_color="#2ecc71",
            )
        except Exception as e:
            self.status_label.configure(
                text=f"Błąd zapisu skina: {e}",
                text_color="#ff5555",
            )

    def handle_add_server(self):
        server_ip = self.server_entry.get().strip()
        if not server_ip:
            self.status_label.configure(
                text="Wpisz najpierw adres serwera!",
                text_color="#f39c12",
            )
            return

        added = add_server_to_servers_dat(self.mc_dir, server_ip, server_ip)
        if added:
            self.server_entry.delete(0, "end")
            self.status_label.configure(
                text=f"Dodano serwer {server_ip} do listy!",
                text_color="#2ecc71",
            )
        else:
            self.status_label.configure(
                text=f"{server_ip} jest już zapisany w servers.dat.",
                text_color="#f39c12",
            )

    def is_version_installed(self, version: str) -> bool:
        if not version or version == "Ładowanie wersji...":
            return False
        version_folder = os.path.join(self.mc_dir, "versions", version)
        jar_file = os.path.join(version_folder, f"{version}.jar")
        json_file = os.path.join(version_folder, f"{version}.json")
        return os.path.isfile(jar_file) and os.path.isfile(json_file)

    def update_version_state_label(self, version: str):
        if not version or version == "Ładowanie wersji...":
            self.version_state_label.configure(
                text="Status wersji: ładowanie listy...", text_color="#8aa899"
            )
            return

        if self.is_version_installed(version):
            self.version_state_label.configure(
                text=f"Wersja {version}: zainstalowana lokalnie",
                text_color="#2ecc71",
            )
        else:
            self.version_state_label.configure(
                text=f"Wersja {version}: do pobrania przy starcie",
                text_color="#f39c12",
            )

    def on_version_change(self, selected_version: str):
        self.update_version_state_label(selected_version)
        self._save_config()

    def update_ram_label(self, value):
        self.ram_value = int(value)
        self.ram_label.configure(text=f"RAM: {self.ram_value} GB")
        self.card_ram.top_label.configure(text=f"{self.ram_value} GB")
        self._save_config()

    def _apply_versions(self, version_list):
        self.versions = version_list
        self.version_menu.configure(values=self.versions)
        chosen = (
            self.saved_version
            if self.saved_version in self.versions
            else self.versions[0]
        )
        self.version_menu.set(chosen)
        self.update_version_state_label(chosen)

    def load_versions(self):
        fallback = [
            "1.21.4",
            "1.21.1",
            "1.20.4",
            "1.20.1",
            "1.19.4",
            "1.18.2",
            "1.16.5",
            "1.8.9",
        ]
        for _ in range(3):
            try:
                all_versions = minecraft_launcher_lib.utils.get_version_list()
                releases = [v["id"] for v in all_versions if v["type"] == "release"]
                if releases:
                    self.after(0, lambda r=releases[:35]: self._apply_versions(r))
                    return
            except Exception:
                time.sleep(1)

        self.after(0, lambda f=fallback: self._apply_versions(f))

    def _write_error_log(self, message: str):
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(message + "\n")
        except Exception:
            pass

    def start_launch_thread(self):
        nick = self.nick_entry.get().strip()
        if not nick:
            self.status_label.configure(
                text="Wpisz najpierw swój nick!", text_color="#ff5555"
            )
            return

        self._save_config()
        self.play_button.configure(state="disabled")
        threading.Thread(target=self.launch_game, args=(nick,), daemon=True).start()

    def launch_game(self, nick):
        version = self.version_menu.get()
        max_step = [1]

        def set_status(text):
            self.after(
                0, lambda t=text: self.status_label.configure(text=t, text_color="white")
            )

        def set_progress(value):
            if max_step[0] > 0:
                val = min(value / max_step[0], 1.0)
                self.after(0, lambda v=val: self.progress_bar.set(v))

        def set_max(new_max):
            max_step[0] = new_max

        callback = {
            "setStatus": set_status,
            "setProgress": set_progress,
            "setMax": set_max,
        }

        try:
            max_retries = 5
            for attempt in range(1, max_retries + 1):
                try:
                    set_status(
                        f"[{version}] Pobieranie plików ({attempt}/{max_retries})..."
                    )
                    minecraft_launcher_lib.install.install_minecraft_version(
                        version, self.mc_dir, callback=callback
                    )
                    break
                except Exception:
                    if attempt == max_retries:
                        raise
                    set_status(f"[{version}] Zerwano połączenie, ponawiam...")
                    time.sleep(2)

            self.after(0, lambda v=version: self.update_version_state_label(v))

            offline_uuid = str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{nick}"))

            options = {
                "username": nick,
                "uuid": offline_uuid,
                "token": "0",
                "jvmArguments": [
                    f"-Xmx{self.ram_value}G",
                    "-Xms1G",
                    "-Dfile.encoding=UTF-8",
                ],
            }

            set_status(f"[{version}] Uruchamianie jako {nick}...")
            command = minecraft_launcher_lib.command.get_minecraft_command(
                version, self.mc_dir, options
            )

            if sys.platform == "win32":
                flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
             
