import os
import subprocess
import sys
import threading
import time
import uuid
import customtkinter as ctk
import minecraft_launcher_lib

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")


def resource_path(relative_path: str) -> str:
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


class EmeraldLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Emerald-Launcher")
        self.geometry("520x465")
        self.resizable(False, False)

        try:
            icon_file = resource_path("icon.ico")
            if os.path.exists(icon_file):
                self.iconbitmap(icon_file)
        except Exception:
            pass

        self.mc_dir = os.path.join(os.getenv("APPDATA"), ".EmeraldLauncherMC")
        os.makedirs(self.mc_dir, exist_ok=True)
        self.log_file = os.path.join(self.mc_dir, "launcher_error.log")

        self.label_title = ctk.CTkLabel(
            self,
            text="Emerald-Launcher",
            font=("Arial", 22, "bold"),
            text_color="#2ecc71",
        )
        self.label_title.pack(pady=(18, 12))

        self.nick_entry = ctk.CTkEntry(
            self,
            placeholder_text="Wpisz swój nick (Non-Premium)...",
            width=320,
            height=38,
        )
        self.nick_entry.pack(pady=8)

        self.version_label = ctk.CTkLabel(self, text="Wybierz wersję gry:")
        self.version_label.pack(pady=(8, 2))

        self.versions = ["Ładowanie wersji..."]
        self.version_menu = ctk.CTkOptionMenu(
            self,
            values=self.versions,
            width=320,
            height=35,
            fg_color="#1f8b4c",
            button_color="#166938",
            button_hover_color="#11522b",
            command=self.on_version_change,
        )
        self.version_menu.pack(pady=4)

        self.version_state_label = ctk.CTkLabel(
            self,
            text="Status wersji: sprawdzanie...",
            font=("Arial", 12),
            text_color="gray",
        )
        self.version_state_label.pack(pady=(2, 4))

        self.ram_value = 4
        self.ram_label = ctk.CTkLabel(
            self, text=f"Przydzielony RAM: {self.ram_value} GB"
        )
        self.ram_label.pack(pady=(8, 2))

        self.ram_slider = ctk.CTkSlider(
            self,
            from_=2,
            to=16,
            number_of_steps=14,
            width=320,
            progress_color="#2ecc71",
            button_color="#27ae60",
            button_hover_color="#1e8449",
            command=self.update_ram_label,
        )
        self.ram_slider.set(self.ram_value)
        self.ram_slider.pack(pady=4)

        self.status_label = ctk.CTkLabel(
            self, text="Gotowy do gry", text_color="gray"
        )
        self.status_label.pack(pady=(12, 2))

        self.progress_bar = ctk.CTkProgressBar(
            self, width=320, progress_color="#2ecc71"
        )
        self.progress_bar.set(0)
        self.progress_bar.pack(pady=4)

        self.play_button = ctk.CTkButton(
            self,
            text="GRAJ",
            font=("Arial", 16, "bold"),
            width=320,
            height=45,
            fg_color="#1f8b4c",
            hover_color="#166938",
            command=self.start_launch_thread,
        )
        self.play_button.pack(pady=(14, 18))

        threading.Thread(target=self.load_versions, daemon=True).start()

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
                text="Status wersji: ładowanie listy...", text_color="gray"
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

    def update_ram_label(self, value):
        self.ram_value = int(value)
        self.ram_label.configure(text=f"Przydzielony RAM: {self.ram_value} GB")

    def _apply_versions(self, version_list):
        self.versions = version_list
        self.version_menu.configure(values=self.versions)
        selected = self.versions[0]
        self.version_menu.set(selected)
        self.update_version_state_label(selected)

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
            set_status(f"[{version}] Sprawdzanie i pobieranie plików gry...")
            minecraft_launcher_lib.install.install_minecraft_version(
                version, self.mc_dir, callback=callback
            )
            self.after(0, lambda v=version: self.update_version_state_label(v))

            offline_uuid = str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{nick}"))

            options = {
                "username": nick,
                "uuid": offline_uuid,
                "token": "0",
                "jvmArguments": [f"-Xmx{self.ram_value}G", f"-Xms1G"],
            }

            set_status(f"[{version}] Uruchamianie Minecrafta jako {nick}...")
            command = minecraft_launcher_lib.command.get_minecraft_command(
                version, self.mc_dir, options
            )
            subprocess.Popen(command, cwd=self.mc_dir)
            set_status(f"Uruchomiono {version} jako {nick}!")
        except Exception as e:
            full_err = str(e)
            print(f"[Emerald-Launcher ERROR] {full_err}", file=sys.stderr)
            self._write_error_log(full_err)
            self.after(
                0,
                lambda err=full_err[:140]: self.status_label.configure(
                    text=f"Błąd: {err}", text_color="#ff5555"
                ),
            )
        finally:
            self.after(0, lambda: self.play_button.configure(state="normal"))


if __name__ == "__main__":
    app = EmeraldLauncher()
    app.mainloop()
    
