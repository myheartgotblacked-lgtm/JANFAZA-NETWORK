# JANFAZA NETWORK

A Windows game launcher focused only on downloading and updating games from GitHub Releases.

## Run
```bat
py -m pip install -r requirements.txt
py main.py
```

## Configure DEAD SIGNAL
Edit `data/games.json` or use the repository field in the app. Replace `YOUR_GITHUB_USERNAME/dead-signal` with the real public GitHub repository.

Create a GitHub Release and attach an asset named exactly `dead-signal-windows.zip`.
The archive should contain `dead_signal.py` and its game files at the archive root.

The launcher downloads the latest release asset, checks the ZIP structure against path traversal, stages extraction, then replaces the installed game folder. It currently downloads the latest release rather than performing binary delta updates.

## Build EXE
```bat
py -m pip install pyinstaller
pyinstaller --noconfirm --onefile --windowed --name JANFAZA-NETWORK main.py
```
