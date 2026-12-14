# JANFAZA NETWORK

A Windows game launcher that installs, updates and runs games from GitHub Releases.

## Run
Double-click `RUN.bat` (requires Python 3.9+).

## Configure DEAD SIGNAL
Press **REPOSITORY** in the app, or edit `data/games.json`.

Create a public GitHub Release with an asset named exactly `dead-signal-windows.zip`
containing `dead_signal.py` and its files.

Folders or files listed in `"keep"` (for example `["saves"]`) survive updates.
Add this field to an existing `data/games.json` if you need it.

## Build EXE
```bat
py -m pip install pyinstaller
py -m PyInstaller --noconfirm --onefile --windowed --name JANFAZA-NETWORK main.py
```
Move the EXE out of `dist` into its own folder. `data` and `Games` are created next to it.
Python games still need Python installed on the player's PC.
