name: Build Windows EXE

on:
  push:
    branches: [ main, master ]
  workflow_dispatch:

jobs:
  build:
    runs-on: windows-latest

    steps:
      - name: Pobranie kodu
        uses: actions/checkout@v4

      - name: Konfiguracja Pythona
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Instalacja bibliotek
        run: |
          python -m pip install --upgrade pip
          pip install customtkinter minecraft-launcher-lib pyinstaller

      - name: Kompilacja do EXE
        run: |
          pyinstaller --noconfirm --onefile --windowed --collect-all customtkinter --name "Alanabrelek-Launcher" launcher.py

      - name: Zapisanie gotowego pliku EXE
        uses: actions/upload-artifact@v4
        with:
          name: Alanabrelek-Launcher-Windows
          path: dist/Alanabrelek-Launcher.exe
