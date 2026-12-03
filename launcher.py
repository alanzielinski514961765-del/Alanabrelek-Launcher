import os
import subprocess
import threading
import uuid
import customtkinter as ctk
import minecraft_launcher_lib

# Wygląd launchera
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class MojLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Mój Launcher MC (Non-Premium)")
        self.geometry("520x430")
        self.resizable(False, False)

        # Katalog gry (osobny folder w AppData, żeby nie gryzł się z innymi launcherami)
        self.mc_dir = os.path.join(os.getenv("APPDATA"), ".MojLauncherMC")
        os.makedirs(self.mc_dir, exist_ok=True)

        # Nagłówek
        self.label_title = ctk.CTkLabel(
            self, text="MÓJ LAUNCHER MINECRAFT", font=("Arial", 22, "bold")
        )
        self.label_title.pack(pady=(20, 15))

        # Pole na nick (Offline / Non-Premium)
        self.nick_entry = ctk.CTkEntry(
            self, placeholder_text="Wpisz swój nick (Non-Premium)...", width=320, height=38
        )
        self.nick_entry.pack(pady=8)

        # Wybór wersji
        self.version_label = ctk.CTkLabel(self, text="Wybierz wersję gry:")
        self.version_label.pack(pady=(8, 2))

        self.versions = ["Ładowanie wersji..."]
        self.version_menu = ctk.CTkOptionMenu(self, values=self.versions, width=320, height=35)
        self.version_menu.pack(pady=4)

        # Suwak RAM
        self.ram_value = 4
        self.ram_label = ctk.CTkLabel(self, text=f"Przydzielony RAM: {self.ram_value} GB")
        self.ram_label.pack(pady=(12, 2))

        self.ram_slider = ctk.CTkSlider(
            self, from_=2, to=16, number_of_steps=14, width=320, command=self.update_ram_label
        )
        self.ram_slider.set(self.ram_value)
        self.ram_slider.pack(pady=4)

        # Pasek postępu i status
        self.status_label = ctk.CTkLabel(self, text="Gotowy do gry", text_color="gray")
        self.status_label.pack(pady=(15, 2))

        self.progress_bar = ctk.CTkProgressBar(self, width=320)
        self.progress_bar.set(0)
        self.progress_bar.pack(pady=4)

        # Przycisk GRAJ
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
        self.play_button.pack(pady=(15, 20))

        # Pobranie listy wersji w tle
        threading.Thread(target=self.load_versions, daemon=True).start()

    def update_ram_label(self, value):
        self.ram_value = int(value)
        self.ram_label.configure(text=f"Przydzielony RAM: {self.ram_value} GB")

    def load_versions(self):
        try:
            all_versions = minecraft_launcher_lib.utils.get_version_list()
            releases = [v["id"] for v in all_versions if v["type"] == "release"]
            if releases:
                self.versions = releases[:35]  # 35 najnowszych wersji wydań
                self.version_menu.configure(values=self.versions)
                self.version_menu.set(self.versions[0])
        except Exception:
            fallback = ["1.21.4", "1.21.1", "1.20.4", "1.20.1", "1.19.4", "1.18.2", "1.16.5", "1.8.9"]
            self.version_menu.configure(values=fallback)
            self.version_menu.set(fallback[0])

    def start_launch_thread(self):
        nick = self.nick_entry.get().strip()
        if not nick:
            self.status_label.configure(text="Wpisz najpierw swój nick!", text_color="#ff5555")
            return

        self.play_button.configure(state="disabled")
        threading.Thread(target=self.launch_game, args=(nick,), daemon=True).start()

    def launch_game(self, nick):
        version = self.version_menu.get()
        max_step = [1]

        def set_status(text):
            self.status_label.configure(text=text, text_color="white")

        def set_progress(value):
            if max_step[0] > 0:
                self.progress_bar.set(min(value / max_step[0], 1.0))

        def set_max(new_max):
            max_step[0] = new_max

        callback = {
            "setStatus": set_status,
            "setProgress": set_progress,
            "setMax": set_max,
        }

        try:
            set_status(f"Pobieranie / sprawdzanie wersji {version}...")
            minecraft_launcher_lib.install.install_minecraft_version(
                version, self.mc_dir, callback=callback
            )

            # Generowanie poprawnego UUID dla trybu offline
            offline_uuid = str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{nick}"))

            options = {
                "username": nick,
                "uuid": offline_uuid,
                "token": "0",
                "jvmArguments": [f"-Xmx{self.ram_value}G", f"-Xms1G"],
            }

            set_status("Uruchamianie Minecrafta...")
            command = minecraft_launcher_lib.command.get_minecraft_command(
                version, self.mc_dir, options
            )
            subprocess.Popen(command)
            set_status(f"Gra uruchomiona jako {nick}!")
        except Exception as e:
            self.status_label.configure(text=f"Błąd: {str(e)[:45]}", text_color="#ff5555")
        finally:
            self.play_button.configure(state="normal")

if __name__ == "__main__":
    app = MojLauncher()
    app.mainloop()
  
