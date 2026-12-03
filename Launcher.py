import json, os, shutil, struct, subprocess, sys, threading, time, uuid
from tkinter import filedialog
import customtkinter as ctk, minecraft_launcher_lib

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")
APP_TITLE = "Emerald-Launcher"

def resource_path(rel):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)

def _nbt_str(v):
    b = v.encode("utf-8")
    return struct.pack(">H", len(b)) + b

def add_server(mc_dir, name, ip):
    p = os.path.join(mc_dir, "servers.dat")
    if os.path.isfile(p):
        try:
            with open(p, "rb") as f:
                if ip.encode("utf-8") in f.read(): return False
        except Exception: pass
    entry = b"\x01" + _nbt_str("hideAddress") + b"\x00" + b"\x08" + _nbt_str("ip") + _nbt_str(ip) + b"\x08" + _nbt_str("name") + _nbt_str(name) + b"\x00"
    lst = b"\x09" + _nbt_str("servers") + b"\x0a" + struct.pack(">i", 1) + entry
    with open(p, "wb") as f:
        f.write(b"\x0a" + _nbt_str("") + lst + b"\x00")
    return True

class EmeraldLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("900x560")
        self.resizable(False, False)
        self.configure(fg_color="#0b120f")
        try:
            ico = resource_path("icon.ico")
            if os.path.exists(ico): self.iconbitmap(ico)
        except Exception: pass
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

    def _load_config(self):
        if os.path.isfile(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f: return json.load(f)
            except Exception: pass
        return {}

    def _save_config(self):
        try:
            d = {"nick": self.nick_entry.get().strip(), "version": self.version_menu.get(), "ram": self.ram_value, "skin_name": self.skin_name, "skin_path": self.config_data.get("skin_path", "")}
            with open(self.config_file, "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False, indent=2)
        except Exception: pass

    def _build_ui(self):
        mf = ctk.CTkFrame(self, fg_color="transparent")
        mf.pack(fill="both", expand=True, padx=18, pady=18)
        lp = ctk.CTkFrame(mf, width=470, fg_color="#121f19", corner_radius=16, border_width=1, border_color="#214032")
        lp.pack(side="left", fill="both", expand=True, padx=(0, 14))
        lp.pack_propagate(False)
        ctk.CTkLabel(lp, text="EMERALD LAUNCHER", font=("Segoe UI", 22, "bold"), text_color="#2ecc71").pack(pady=(18, 2))
        ctk.CTkLabel(lp, text="Non-Premium • Profil lokalny", font=("Segoe UI", 12), text_color="#8aa899").pack(pady=(0, 10))
        self.preview_canvas = ctk.CTkCanvas(lp, width=416, height=300, bg="#09110d", highlightthickness=1, highlightbackground="#1e3b2e")
        self.preview_canvas.pack(pady=4)
        self._draw_character_preview()
        bf = ctk.CTkFrame(lp, fg_color="#172921", corner_radius=12)
        bf.pack(fill="x", padx=24, pady=(12, 16))
        ctk.CTkLabel(bf, text="Serwery offline działają normalnie • Realms wymaga konta premium", font=("Segoe UI", 12), text_color="#b4dec8", wraplength=390).pack(padx=12, pady=10)
        rp = ctk.CTkFrame(mf, width=376, fg_color="#121f19", corner_radius=16, border_width=1, border_color="#214032")
        rp.pack(side="right", fill="both")
        rp.pack_propagate(False)
        ctk.CTkLabel(rp, text="ZAGRAJ", font=("Segoe UI", 23, "bold"), text_color="#ffffff").pack(pady=(16, 8))
        self.nick_entry = ctk.CTkEntry(rp, placeholder_text="Twój nick w grze...", font=("Segoe UI", 13), width=324, height=36, fg_color="#09110d", border_color="#254a39")
        self.nick_entry.pack(pady=4)
        if self.config_data.get("nick"): self.nick_entry.insert(0, self.config_data["nick"])
        self.versions = ["Ładowanie wersji..."]
        self.version_menu = ctk.CTkOptionMenu(rp, values=self.versions, font=("Segoe UI", 13, "bold"), width=324, height=36, fg_color="#1b7a43", button_color="#145c32", button_hover_color="#0f4726", command=self.on_version_change)
        self.version_menu.pack(pady=(6, 2))
        self.version_state_label = ctk.CTkLabel(rp, text="Status wersji: sprawdzanie...", font=("Segoe UI", 11), text_color="#8aa899", wraplength=324)
        self.version_state_label.pack(pady=(0, 6))
        self.ram_label = ctk.CTkLabel(rp, text=f"RAM: {self.ram_value} GB", font=("Segoe UI", 12, "bold"))
        self.ram_label.pack(pady=(0, 2))
        self.ram_slider = ctk.CTkSlider(rp, from_=2, to=16, number_of_steps=14, width=324, progress_color="#2ecc71", button_color="#27ae60", button_hover_color="#1e8449", command=self.update_ram_label)
        self.ram_slider.set(self.ram_value)
        self.ram_slider.pack(pady=(2, 8))
        sr = ctk.CTkFrame(rp, fg_color="transparent")
        sr.pack(fill="x", padx=26, pady=(0, 8))
        ctk.CTkButton(sr, text="Skin (.png)", font=("Segoe UI", 12, "bold"), width=110, height=32, fg_color="#192e25", hover_color="#223e32", border_width=1, border_color="#2ecc71", command=self.choose_skin).pack(side="left")
        self.skin_label = ctk.CTkLabel(sr, text=f"Skin: {self.skin_name}", font=("Segoe UI", 11), text_color="#b4dec8", anchor="w")
        self.skin_label.pack(side="left", padx=(10, 0), fill="x", expand=True)
        vr = ctk.CTkFrame(rp, fg_color="transparent")
        vr.pack(fill="x", padx=26, pady=(0, 10))
        self.server_entry = ctk.CTkEntry(vr, placeholder_text="Adres serwera...", font=("Segoe UI", 12), width=204, height=32, fg_color="#09110d", border_color="#254a39")
        self.server_entry.pack(side="left", padx=(0, 8))
        ctk.CTkButton(vr, text="Dodaj", font=("Segoe UI", 12, "bold"), width=112, height=32, fg_color="#192e25", hover_color="#223e32", border_width=1, border_color="#2ecc71", command=self.handle_add_server).pack(side="right")
        self.play_button = ctk.CTkButton(rp, text="GRAJ", font=("Segoe UI", 18, "bold"), width=324, height=46, fg_color="#2ecc71", text_color="#07120c", hover_color="#25b863", command=self.start_launch_thread)
        self.play_button.pack(pady=(2, 6))
        self.status_label = ctk.CTkLabel(rp, text="Gotowy do gry", font=("Segoe UI", 11), text_color="#b5c7be", wraplength=324)
        self.status_label.pack(pady=(2, 2))
        self.progress_bar = ctk.CTkProgressBar(rp, width=324, progress_color="#2ecc71")
        self.progress_bar.set(0)
        self.progress_bar.pack(pady=(2, 10))
        cf = ctk.CTkFrame(rp, fg_color="transparent")
        cf.pack(fill="x", padx=26, pady=(0, 10))
        self.card_ram = self._make_card(cf, f"{self.ram_value} GB", "RAM")
        self.card_ram.pack(side="left", expand=True, padx=(0, 5))
        self._make_card(cf, "OFFLINE", "TRYB").pack(side="left", expand=True, padx=5)
        self._make_card(cf, "MULTIPLAYER", "LISTA").pack(side="left", expand=True, padx=(5, 0))
                def _make_card(self, parent, top, bot):
        f = ctk.CTkFrame(parent, fg_color="#09110d", corner_radius=8, border_width=1, border_color="#214032")
        lt = ctk.CTkLabel(f, text=top, font=("Segoe UI", 10, "bold"), text_color="#2ecc71")
        lt.pack(pady=(5, 0))
        ctk.CTkLabel(f, text=bot, font=("Segoe UI", 9), text_color="#7b9488").pack(pady=(0, 5))
        f.top_label = lt
        return f

    def _draw_character_preview(self):
        c = self.preview_canvas
        c.delete("all")
        c.create_rectangle(0, 0, 416, 220, fill="#09140f", outline="")
        c.create_rectangle(0, 220, 416, 300, fill="#11241b", outline="")
        c.create_line(0, 220, 416, 220, fill="#2ecc71", width=2)
        cx = 208
        c.create_rectangle(cx - 28, 48, cx + 28, 104, fill="#2ecc71", outline="#a8f5c8", width=2)
        c.create_rectangle(cx - 18, 70, cx - 6, 80, fill="#09140f", outline="")
        c.create_rectangle(cx + 6, 70, cx + 18, 80, fill="#09140f", outline="")
        c.create_rectangle(cx - 32, 106, cx + 32, 182, fill="#198754", outline="#2ecc71", width=2)
        c.create_rectangle(cx - 56, 108, cx - 34, 176, fill="#25b863", outline="#11241b", width=1)
        c.create_rectangle(cx + 34, 108, cx + 56, 176, fill="#25b863", outline="#11241b", width=1)
        c.create_rectangle(cx - 30, 184, cx - 2, 250, fill="#0f1f18", outline="#2ecc71", width=1)
        c.create_rectangle(cx + 2, 184, cx + 30, 250, fill="#0f1f18", outline="#2ecc71", width=1)

    def choose_skin(self):
        fp = filedialog.askopenfilename(title="Wybierz plik skina (.png)", filetypes=[("Plik PNG", "*.png")])
        if not fp: return
        try:
            dst = os.path.join(self.skins_dir, "skin.png")
            shutil.copy2(fp, dst)
            self.skin_name = os.path.basename(fp)
            self.config_data["skin_path"] = dst
            self.config_data["skin_name"] = self.skin_name
            self.skin_label.configure(text=f"Skin: {self.skin_name}")
            self._save_config()
            self.status_label.configure(text=f"Zapisano skin: {self.skin_name}", text_color="#2ecc71")
        except Exception as e:
            self.status_label.configure(text=f"Błąd zapisu skina: {e}", text_color="#ff5555")

    def handle_add_server(self):
        ip = self.server_entry.get().strip()
        if not ip:
            self.status_label.configure(text="Wpisz najpierw adres serwera!", text_color="#f39c12")
            return
        if add_server(self.mc_dir, ip, ip):
            self.server_entry.delete(0, "end")
            self.status_label.configure(text=f"Dodano serwer {ip} do listy!", text_color="#2ecc71")
        else:
            self.status_label.configure(text=f"{ip} jest już zapisany w servers.dat.", text_color="#f39c12")

    def is_version_installed(self, v):
        if not v or v == "Ładowanie wersji...": return False
        vf = os.path.join(self.mc_dir, "versions", v)
        return os.path.isfile(os.path.join(vf, f"{v}.jar")) and os.path.isfile(os.path.join(vf, f"{v}.json"))

    def update_version_state_label(self, v):
        if not v or v == "Ładowanie wersji...":
            self.version_state_label.configure(text="Status wersji: ładowanie listy...", text_color="#8aa899")
        elif self.is_version_installed(v):
            self.version_state_label.configure(text=f"Wersja {v}: zainstalowana lokalnie", text_color="#2ecc71")
        else:
            self.version_state_label.configure(text=f"Wersja {v}: do pobrania przy starcie", text_color="#f39c12")

    def on_version_change(self, v):
        self.update_version_state_label(v)
        self._save_config()

    def update_ram_label(self, val):
        self.ram_value = int(val)
        self.ram_label.configure(text=f"RAM: {self.ram_value} GB")
        self.card_ram.top_label.configure(text=f"{self.ram_value} GB")
        self._save_config()

    def _apply_versions(self, lst):
        self.versions = lst
        self.version_menu.configure(values=self.versions)
        ch = self.saved_version if self.saved_version in self.versions else self.versions[0]
        self.version_menu.set(ch)
        self.update_version_state_label(ch)

    def load_versions(self):
        fb = ["1.21.4", "1.21.1", "1.20.4", "1.20.1", "1.19.4", "1.18.2", "1.16.5", "1.8.9"]
        for _ in range(3):
            try:
                rels = [v["id"] for v in minecraft_launcher_lib.utils.get_version_list() if v["type"] == "release"]
                if rels:
                    self.after(0, lambda r=rels[:35]: self._apply_versions(r))
                    return
            except Exception:
                time.sleep(1)
        self.after(0, lambda f=fb: self._apply_versions(f))

    def start_launch_thread(self):
        nick = self.nick_entry.get().strip()
        if not nick:
            self.status_label.configure(text="Wpisz najpierw swój nick!", text_color="#ff5555")
            return
        self._save_config()
        self.play_button.configure(state="disabled")
        threading.Thread(target=self.launch_game, args=(nick,), daemon=True).start()

    def launch_game(self, nick):
        v = self.version_menu.get()
        mx = [1]
        cb = {
            "setStatus": lambda t: self.after(0, lambda s=t: self.status_label.configure(text=s, text_color="white")),
            "setProgress": lambda val: self.after(0, lambda p=min(val / mx[0], 1.0): self.progress_bar.set(p)) if mx[0] > 0 else None,
            "setMax": lambda n: mx.__setitem__(0, n),
        }
        try:
            for att in range(1, 6):
                try:
                    cb["setStatus"](f"[{v}] Pobieranie ({att}/5)...")
                    minecraft_launcher_lib.install.install_minecraft_version(v, self.mc_dir, callback=cb)
                    break
                except Exception:
                    if att == 5: raise
                    cb["setStatus"](f"[{v}] Ponawiam...")
                    time.sleep(2)
            self.after(0, lambda ver=v: self.update_version_state_label(ver))
            opts = {"username": nick, "uuid": str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{nick}")), "token": "0", "jvmArguments": [f"-Xmx{self.ram_value}G", "-Xms1G", "-Dfile.encoding=UTF-8"]}
            cb["setStatus"](f"[{v}] Uruchamianie jako {nick}...")
            cmd = minecraft_launcher_lib.command.get_minecraft_command(v, self.mc_dir, opts)
            if sys.platform == "win32":
                flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                subprocess.Popen(cmd, cwd=self.mc_dir, creationflags=flags, close_fds=True)
            else:
                subprocess.Popen(cmd, cwd=self.mc_dir, start_new_session=True)
            cb["setStatus"](f"Uruchomiono {v} jako {nick}!")
        except Exception as e:
            err = str(e)
            try:
                with open(self.log_file, "a", encoding="utf-8") as f: f.write(err + "\n")
            except Exception: pass
            self.after(0, lambda msg=err[:140]: self.status_label.configure(text=f"Błąd: {msg}", text_color="#ff5555"))
        finally:
            self.after(0, lambda: self.play_button.configure(state="normal"))

if __name__ == "__main__":
    EmeraldLauncher().mainloop()
    
