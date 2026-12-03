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

TITLE = "Emerald-Launcher"


def get_asset(path: str) -> str:
    root = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, path)


def nbt_text(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack(">H", len(raw)) + raw


def save_server_entry(game_dir: str, label: str, address: str) -> bool:
    dat = os.path.join(game_dir, "servers.dat")
    if os.path.isfile(dat):
        try:
            with open(dat, "rb") as handle:
                if address.encode("utf-8") in handle.read():
                    return False
        except OSError:
            pass

    item = (
        b"\x01" + nbt_text("hideAddress") + b"\x00"
        + b"\x08" + nbt_text("ip") + nbt_text(address)
        + b"\x08" + nbt_text("name") + nbt_text(label)
        + b"\x00"
    )
    servers_list = (
        b"\x09" + nbt_text("servers") + b"\x0a"
        + struct.pack(">i", 1) + item
    )
    packet = b"\x0a" + nbt_text("") + servers_list + b"\x00"

    with open(dat, "wb") as handle:
        handle.write(packet)
    return True


class LauncherApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(TITLE)
        self.geometry("900x560")
        self.resizable(False, False)
        self.configure(fg_color="#0b120f")

        self.game_dir = os.path.join(os.getenv("APPDATA"), ".EmeraldLauncherMC")
        self.skins_dir = os.path.join(self.game_dir, "skins")
        self.cfg_path = os.path.join(self.game_dir, "launcher_config.json")
        self.err_path = os.path.join(self.game_dir, "launcher_error.log")

        os.makedirs(self.game_dir, exist_ok=True)
        os.makedirs(self.skins_dir, exist_ok=True)

        self._apply_window_icon()

        self.cfg = self._read_cfg()
        self.ram = int(self.cfg.get("ram", 4))
        self.preferred_ver = self.cfg.get("version", "")
        self.skin_title = self.cfg.get("skin_name", "Domyślny")

        self._setup_layout()
        threading.Thread(target=self._fetch_versions, daemon=True).start()

    def _apply_window_icon(self):
        try:
            ico = get_asset("icon.ico")
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            pass

    def _read_cfg(self) -> dict:
        if os.path.isfile(self.cfg_path):
            try:
                with open(self.cfg_path, "r", encoding="utf-8") as handle:
                    return json.load(handle)
            except Exception:
                pass
        return {}

    def _write_cfg(self):
        payload = {
            "nick": self.nick_input.get().strip(),
            "version": self.ver_box.get(),
            "ram": self.ram,
            "skin_name": self.skin_title,
            "skin_path": self.cfg.get("skin_path", ""),
        }
        try:
            with open(self.cfg_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _setup_layout(self):
        root_box = ctk.CTkFrame(self, fg_color="transparent")
        root_box.pack(fill="both", expand=True, padx=18, pady=18)

        self._build_preview_column(root_box)
        self._build_controls_column(root_box)

    def _build_preview_column(self, parent):
        left = ctk.CTkFrame(
            parent,
            width=470,
            fg_color="#121f19",
            corner_radius=16,
            border_width=1,
            border_color="#214032",
        )
        left.pack(side="left", fill="both", expand=True, padx=(0, 14))
        left.pack_propagate(False)

        ctk.CTkLabel(
            left,
            text="EMERALD LAUNCHER",
            font=("Segoe UI", 22, "bold"),
            text_color="#2ecc71",
        ).pack(pady=(18, 2))

        ctk.CTkLabel(
            left,
            text="Non-Premium • Profil lokalny",
            font=("Segoe UI", 12),
            text_color="#8aa899",
        ).pack(pady=(0, 10))

        self.canvas = ctk.CTkCanvas(
            left,
            width=416,
            height=300,
            bg="#09110d",
            highlightthickness=1,
            highlightbackground="#1e3b2e",
        )
        self.canvas.pack(pady=4)
        self._draw_avatar()

        tip_box = ctk.CTkFrame(left, fg_color="#172921", corner_radius=12)
        tip_box.pack(fill="x", padx=24, pady=(12, 16))

        ctk.CTkLabel(
            tip_box,
            text="Serwery offline działają normalnie • Realms wymaga konta premium",
            font=("Segoe UI", 12),
            text_color="#b4dec8",
            wraplength=390,
        ).pack(padx=12, pady=10)

    def _build_controls_column(self, parent):
        right = ctk.CTkFrame(
            parent,
            width=376,
            fg_color="#121f19",
            corner_radius=16,
            border_width=1,
            border_color="#214032",
        )
        right.pack(side="right", fill="both")
        right.pack_propagate(False)

        ctk.CTkLabel(
            right,
            text="ZAGRAJ",
            font=("Segoe UI", 23, "bold"),
            text_color="#ffffff",
        ).pack(pady=(16, 8))

        self.nick_input = ctk.CTkEntry(
            right,
            placeholder_text="Twój nick w grze...",
            font=("Segoe UI", 13),
            width=324,
            height=36,
            fg_color="#09110d",
            border_color="#254a39",
        )
        self.nick_input.pack(pady=4)
        if self.cfg.get("nick"):
            self.nick_input.insert(0, self.cfg["nick"])

        self.ver_box = ctk.CTkOptionMenu(
            right,
            values=["Ładowanie wersji..."],
            font=("Segoe UI", 13, "bold"),
            width=324,
            height=36,
            fg_color="#1b7a43",
            button_color="#145c32",
            button_hover_color="#0f4726",
            command=self._on_version_pick,
        )
        self.ver_box.pack(pady=(6, 2))

        self.ver_status = ctk.CTkLabel(
            right,
            text="Status wersji: sprawdzanie...",
            font=("Segoe UI", 11),
            text_color="#8aa899",
            wraplength=324,
        )
        self.ver_status.pack(pady=(0, 6))

        self.ram_text = ctk.CTkLabel(
            right,
            text=f"RAM: {self.ram} GB",
            font=("Segoe UI", 12, "bold"),
        )
        self.ram_text.pack(pady=(0, 2))

        self.ram_bar = ctk.CTkSlider(
            right,
            from_=2,
            to=16,
            number_of_steps=14,
            width=324,
            progress_color="#2ecc71",
            button_color="#27ae60",
            button_hover_color="#1e8449",
            command=self._on_ram_change,
        )
        self.ram_bar.set(self.ram)
        self.ram_bar.pack(pady=(2, 8))

        skin_line = ctk.CTkFrame(right, fg_color="transparent")
        skin_line.pack(fill="x", padx=26, pady=(0, 8))

        ctk.CTkButton(
            skin_line,
            text="Skin (.png)",
            font=("Segoe UI", 12, "bold"),
            width=110,
            height=32,
            fg_color="#192e25",
            hover_color="#223e32",
            border_width=1,
            border_color="#2ecc71",
            command=self._pick_skin,
        ).pack(side="left")

        self.skin_info = ctk.CTkLabel(
            skin_line,
            text=f"Skin: {self.skin_title}",
            font=("Segoe UI", 11),
            text_color="#b4dec8",
            anchor="w",
        )
        self.skin_info.pack(side="left", padx=(10, 0), fill="x", expand=True)

        srv_line = ctk.CTkFrame(right, fg_color="transparent")
        srv_line.pack(fill="x", padx=26, pady=(0, 10))

        self.srv_input = ctk.CTkEntry(
            srv_line,
            placeholder_text="Adres serwera...",
            font=("Segoe UI", 12),
            width=204,
            height=32,
            fg_color="#09110d",
            border_color="#254a39",
        )
        self.srv_input.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            srv_line,
            text="Dodaj",
            font=("Segoe UI", 12, "bold"),
            width=112,
            height=32,
            fg_color="#192e25",
            hover_color="#223e32",
            border_width=1,
            border_color="#2ecc71",
            command=self._on_add_server,
        ).pack(side="right")

        self.play_btn = ctk.CTkButton(
            right,
            text="GRAJ",
            font=("Segoe UI", 18, "bold"),
            width=324,
            height=46,
            fg_color="#2ecc71",
            text_color="#07120c",
            hover_color="#25b863",
            command=self._start_game_thread,
        )
        self.play_btn.pack(pady=(2, 6))

        self.status_lbl = ctk.CTkLabel(
            right,
            text="Gotowy do gry",
            font=("Segoe UI", 11),
            text_color="#b5c7be",
            wraplength=324,
        )
        self.status_lbl.pack(pady=(2, 2))

        self.progress = ctk.CTkProgressBar(right, width=324, progress_color="#2ecc71")
        self.progress.set(0)
        self.progress.pack(pady=(2, 10))

        cards = ctk.CTkFrame(right, fg_color="transparent")
        cards.pack(fill="x", padx=26, pady=(0, 10))

        self.ram_card = self._build_badge(cards, f"{self.ram} GB", "RAM")
        self.ram_card.pack(side="left", expand=True, padx=(0, 5))
        self._build_badge(cards, "OFFLINE", "TRYB").pack(side="left", expand=True, padx=5)
        self._build_badge(cards, "MULTIPLAYER", "LISTA").pack(side="left", expand=True, padx=(5, 0))

    def _build_badge(self, parent, title: str, subtitle: str):
        box = ctk.CTkFrame(
            parent,
            fg_color="#09110d",
            corner_radius=8,
            border_width=1,
            border_color="#214032",
        )
        top_lbl = ctk.CTkLabel(box, text=title, font=("Segoe UI", 10, "bold"), text_color="#2ecc71")
        top_lbl.pack(pady=(5, 0))
        ctk.CTkLabel(box, text=subtitle, font=("Segoe UI", 9), text_color="#7b9488").pack(pady=(0, 5))
        box.top_lbl = top_lbl
        return box

    def _draw_avatar(self):
        c = self.canvas
        c.delete("all")
        c.create_rectangle(0, 0, 416, 220, fill="#09140f", outline="")
        c.create_rectangle(0, 220, 416, 300, fill="#11241b", outline="")
        c.create_line(0, 220, 416, 220, fill="#2ecc71", width=2)

        mid = 208
        c.create_rectangle(mid - 28, 48, mid + 28, 104, fill="#2ecc71", outline="#a8f5c8", width=2)
        c.create_rectangle(mid - 18, 70, mid - 6, 80, fill="#09140f", outline="")
        c.create_rectangle(mid + 6, 70, mid + 18, 80, fill="#09140f", outline="")
        c.create_rectangle(mid - 32, 106, mid + 32, 182, fill="#198754", outline="#2ecc71", width=2)
        c.create_rectangle(mid - 56, 108, mid - 34, 176, fill="#25b863", outline="#11241b", width=1)
        c.create_rectangle(mid + 34, 108, mid + 56, 176, fill="#25b863", outline="#11241b", width=1)
        c.create_rectangle(mid - 30, 184, mid - 2, 250, fill="#0f1f18", outline="#2ecc71", width=1)
        c.create_rectangle(mid + 2, 184, mid + 30, 250, fill="#0f1f18", outline="#2ecc71", width=1)

    def _pick_skin(self):
        chosen = filedialog.askopenfilename(
            title="Wybierz plik skina (.png)",
            filetypes=[("Plik PNG", "*.png")],
        )
        if not chosen:
            return

        try:
            saved_path = os.path.join(self.skins_dir, "skin.png")
            shutil.copy2(chosen, saved_path)
            self.skin_title = os.path.basename(chosen)
            self.cfg["skin_path"] = saved_path
            self.cfg["skin_name"] = self.skin_title
            self.skin_info.configure(text=f"Skin: {self.skin_title}")
            self._write_cfg()
            self.status_lbl.configure(text=f"Zapisano skin: {self.skin_title}", text_color="#2ecc71")
        except Exception as err:
            self.status_lbl.configure(text=f"Błąd zapisu skina: {err}", text_color="#ff5555")

    def _on_add_server(self):
        addr = self.srv_input.get().strip()
        if not addr:
            self.status_lbl.configure(text="Wpisz najpierw adres serwera!", text_color="#f39c12")
            return

        if save_server_entry(self.game_dir, addr, addr):
            self.srv_input.delete(0, "end")
            self.status_lbl.configure(text=f"Dodano serwer {addr} do listy!", text_color="#2ecc71")
        else:
            self.status_lbl.configure(text=f"{addr} jest już zapisany w servers.dat.", text_color="#f39c12")

    def _has_local_version(self, ver: str) -> bool:
        if not ver or ver == "Ładowanie wersji...":
            return False
        folder = os.path.join(self.game_dir, "versions", ver)
        jar = os.path.join(folder, f"{ver}.jar")
        meta = os.path.join(folder, f"{ver}.json")
        return os.path.isfile(jar) and os.path.isfile(meta)

    def _refresh_version_label(self, ver: str):
        if not ver or ver == "Ładowanie wersji...":
            self.ver_status.configure(text="Status wersji: ładowanie listy...", text_color="#8aa899")
        elif self._has_local_version(ver):
            self.ver_status.configure(text=f"Wersja {ver}: zainstalowana lokalnie", text_color="#2ecc71")
        else:
            self.ver_status.configure(text=f"Wersja {ver}: do pobrania przy starcie", text_color="#f39c12")

    def _on_version_pick(self, ver: str):
        self._refresh_version_label(ver)
        self._write_cfg()

    def _on_ram_change(self, raw_val):
        self.ram = int(raw_val)
        self.ram_text.configure(text=f"RAM: {self.ram} GB")
        self.ram_card.top_lbl.configure(text=f"{self.ram} GB")
        self._write_cfg()

    def _set_version_choices(self, items: list):
        self.ver_box.configure(values=items)
        active = self.preferred_ver if self.preferred_ver in items else items[0]
        self.ver_box.set(active)
        self._refresh_version_label(active)

    def _fetch_versions(self):
        backup = ["1.21.4", "1.21.1", "1.20.4", "1.20.1", "1.19.4", "1.18.2", "1.16.5", "1.8.9"]
        for _ in range(3):
            try:
                all_items = minecraft_launcher_lib.utils.get_version_list()
                releases = [item["id"] for item in all_items if item["type"] == "release"]
                if releases:
                    top_releases = releases[:35]
                    self.after(0, lambda v=top_releases: self._set_version_choices(v))
                    return
            except Exception:
                time.sleep(1)

        self.after(0, lambda v=backup: self._set_version_choices(v))

    def _log_error(self, text: str):
        try:
            with open(self.err_path, "a", encoding="utf-8") as handle:
                handle.write(text + "\n")
        except Exception:
            pass

    def _start_game_thread(self):
        nick = self.nick_input.get().strip()
        if not nick:
            self.status_lbl.configure(text="Wpisz najpierw swój nick!", text_color="#ff5555")
            return

        self._write_cfg()
        self.play_btn.configure(state="disabled")
        threading.Thread(target=self._run_game, args=(nick,), daemon=True).start()

    def _run_game(self, nick: str):
        ver = self.ver_box.get()
        total_steps = [1]

        def push_status(msg: str):
            self.after(0, lambda m=msg: self.status_lbl.configure(text=m, text_color="white"))

        def push_progress(val: float):
            if total_steps[0] > 0:
                ratio = min(val / total_steps[0], 1.0)
                self.after(0, lambda r=ratio: self.progress.set(r))

        def push_max(new_max: int):
            total_steps[0] = new_max

        hooks = {
            "setStatus": push_status,
            "setProgress": push_progress,
            "setMax": push_max,
        }

        try:
            for attempt in range(1, 6):
                try:
                    push_status(f"[{ver}] Pobieranie ({attempt}/5)...")
                    minecraft_launcher_lib.install.install_minecraft_version(
                        ver, self.game_dir, callback=hooks
                    )
                    break
                except Exception:
                    if attempt == 5:
                        raise
                    push_status(f"[{ver}] Ponawiam połączenie...")
                    time.sleep(2)

            self.after(0, lambda v=ver: self._refresh_version_label(v))

            player_id = str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{nick}"))
            launch_opts = {
                "username": nick,
                "uuid": player_id,
                "token": "0",
                "jvmArguments": [
                    f"-Xmx{self.ram}G",
                    "-Xms1G",
                    "-Dfile.encoding=UTF-8",
                ],
            }

            push_status(f"[{ver}] Uruchamianie jako {nick}...")
            cmd = minecraft_launcher_lib.command.get_minecraft_command(
                ver, self.game_dir, launch_opts
            )

            if sys.platform == "win32":
                win_flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                subprocess.Popen(
                    cmd,
                    cwd=self.game_dir,
                    creationflags=win_flags,
                    close_fds=True,
                )
            else:
                subprocess.Popen(cmd, cwd=self.game_dir, start_new_session=True)

            push_status(f"Uruchomiono {ver} jako {nick}!")
        except Exception as err:
            details = str(err)
            self._log_error(details)
            self.after(
                0,
                lambda msg=details[:140]: self.status_lbl.configure(
                    text=f"Błąd: {msg}", text_color="#ff5555"
                ),
            )
        finally:
            self.after(0, lambda: self.play_btn.configure(state="normal"))


if __name__ == "__main__":
    app = LauncherApp()
    app.mainloop()
        
