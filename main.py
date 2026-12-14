import sys, json, os, zipfile, shutil, subprocess, hashlib, urllib.request, urllib.error
from pathlib import Path
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QMessageBox, QProgressBar, QInputDialog, QLineEdit)

# In a PyInstaller build __file__ points to a temporary folder, so use the EXE location.
ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
DATA = ROOT / "data"
GAMES = DATA / "games.json"
INSTALLS = ROOT / "Games"
AGENT = {"User-Agent": "JANFAZA-NETWORK/1.1"}

DEFAULT_GAMES = [{
    "id": "dead-signal",
    "name": "DEAD SIGNAL",
    "description": "10-player survival multiplayer prototype",
    "repository": "YOUR_GITHUB_USERNAME/dead-signal",
    "asset_name": "dead-signal-windows.zip",
    "install_dir": "DeadSignal",
    "executable": "dead_signal.py",
    "keep": ["saves"]
}]

def save_games(games):
    DATA.mkdir(exist_ok=True)
    GAMES.write_text(json.dumps(games, indent=2, ensure_ascii=False), encoding="utf-8")

def load_games():
    DATA.mkdir(exist_ok=True)
    if not GAMES.exists():
        old = ROOT / "games.json"
        if old.exists():
            shutil.copy2(old, GAMES)
        else:
            save_games(DEFAULT_GAMES)
    try:
        return json.loads(GAMES.read_text(encoding="utf-8-sig"))
    except Exception:
        return [dict(g) for g in DEFAULT_GAMES]

def configured(game):
    repo = game.get("repository", "")
    return repo.count("/") == 1 and "YOUR_GITHUB_USERNAME" not in repo

def installed_version(game):
    folder = INSTALLS / game["install_dir"]
    if not (folder / game["executable"]).is_file():
        return None
    marker = folder / ".version"
    return marker.read_text(encoding="utf-8").strip() if marker.exists() else "unknown"

def latest_release(repo):
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(url, headers={**AGENT, "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        hints = {404: "مخزن یا Release پیدا نشد (مخزن باید public باشد).",
                 403: "محدودیت درخواست GitHub؛ کمی بعد دوباره امتحان کن.",
                 429: "محدودیت درخواست GitHub؛ کمی بعد دوباره امتحان کن."}
        raise RuntimeError(hints.get(e.code, f"خطای GitHub: HTTP {e.code}"))

class Checker(QThread):
    found = Signal(str, str)

    def __init__(self, games):
        super().__init__()
        self.games = [dict(g) for g in games if configured(g)]

    def run(self):
        for game in self.games:
            try:
                self.found.emit(game["id"], latest_release(game["repository"]).get("tag_name", ""))
            except Exception:
                pass  # offline: the library still works

class Installer(QThread):
    progress = Signal(int)
    done = Signal(str, str)
    failed = Signal(str)

    def __init__(self, game):
        super().__init__()
        self.game = dict(game)

    def run(self):
        try:
            self.install()
        except PermissionError:
            self.failed.emit("دسترسی به فایل‌ها ممکن نیست. اگر بازی باز است آن را ببند.")
        except Exception as e:
            self.failed.emit(str(e))

    def install(self):
        game = self.game
        release = latest_release(game["repository"])
        tag = release.get("tag_name", "latest")
        assets = release.get("assets", [])
        asset = next((a for a in assets if a.get("name") == game["asset_name"]), None)
        if not asset:
            names = ", ".join(a.get("name", "") for a in assets) or "هیچ"
            raise RuntimeError(f"فایل {game['asset_name']} در Release نیست. فایل‌های موجود: {names}")

        package = ROOT / "downloads" / (game["asset_name"] + ".part")
        package.parent.mkdir(exist_ok=True)
        temp = INSTALLS / (game["install_dir"] + "_staging")
        try:
            sha, size = hashlib.sha256(), 0
            req = urllib.request.Request(asset["browser_download_url"], headers=AGENT)
            with urllib.request.urlopen(req, timeout=60) as r, open(package, "wb") as f:
                total = asset.get("size", 0)
                while chunk := r.read(256 * 1024):
                    f.write(chunk)
                    sha.update(chunk)
                    size += len(chunk)
                    if total:
                        self.progress.emit(min(99, size * 100 // total))
            if asset.get("size") and size != asset["size"]:
                raise RuntimeError("دانلود ناقص است؛ دوباره امتحان کن.")
            digest = asset.get("digest") or ""
            if digest.startswith("sha256:") and digest[7:] != sha.hexdigest():
                raise RuntimeError("فایل دانلودشده خراب است (SHA-256 مطابقت ندارد).")

            if temp.exists():
                shutil.rmtree(temp)
            temp.mkdir(parents=True)
            with zipfile.ZipFile(package) as z:
                for info in z.infolist():
                    if not (temp / info.filename).resolve().is_relative_to(temp.resolve()):
                        raise RuntimeError("آرشیو شامل مسیر غیرمجاز است.")
                z.extractall(temp)
            self.replace(temp, tag)
        finally:
            package.unlink(missing_ok=True)
            shutil.rmtree(temp, ignore_errors=True)
        self.progress.emit(100)
        self.done.emit(game["id"], tag)

    def replace(self, temp, tag):
        game = self.game
        source, items = temp, list(temp.iterdir())
        # Accept archives that wrap everything in one top-level folder.
        if not (temp / game["executable"]).is_file() and len(items) == 1 and items[0].is_dir():
            source = items[0]
        if not (source / game["executable"]).is_file():
            raise RuntimeError(f"فایل {game['executable']} داخل آرشیو نیست؛ نسخه قبلی دست‌نخورده ماند.")

        install = INSTALLS / game["install_dir"]
        for name in game.get("keep", []):  # carry saves/settings over to the new version
            old, new = install / name, source / name
            if old.is_dir():
                shutil.copytree(old, new, dirs_exist_ok=True)
            elif old.is_file():
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(old, new)
        (source / ".version").write_text(tag, encoding="utf-8")

        backup = INSTALLS / (game["install_dir"] + "_backup")
        if backup.exists():
            if install.exists():
                shutil.rmtree(backup)
            else:
                backup.rename(install)  # recover from an interrupted update
        if install.exists():
            install.rename(backup)
        try:
            source.rename(install)
        except OSError:
            if backup.exists():
                backup.rename(install)
            raise
        shutil.rmtree(backup, ignore_errors=True)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("JANFAZA NETWORK")
        self.resize(920, 620)
        self.setMinimumSize(760, 520)
        self.games = load_games()
        self.latest, self.processes = {}, {}
        self.worker = self.checker = None
        self.setStyleSheet("""
            QMainWindow, QWidget { background:#0b0d12; color:#f1f3f7; font-family:Segoe UI; }
            QLabel#muted { color:#9aa3b2; background:transparent; }
            QFrame#panel { background:#151923; border:1px solid #272e3c; border-radius:14px; }
            QPushButton { background:#d92735; color:white; border:0; border-radius:9px; padding:11px 18px; font-weight:700; }
            QPushButton:hover { background:#f13b49; }
            QPushButton#secondary { background:#2a3140; }
            QPushButton:disabled, QPushButton#secondary:disabled { background:#454b57; color:#b8bdc7; }
            QProgressBar { background:#252b36; border:0; border-radius:6px; height:12px; text-align:center; }
            QProgressBar::chunk { background:#e33140; border-radius:6px; }
        """)
        root = QWidget(); self.setCentralWidget(root)
        layout = QVBoxLayout(root); layout.setContentsMargins(28, 24, 28, 24); layout.setSpacing(18)
        top = QHBoxLayout()
        brand = QLabel("JANFAZA"); brand.setStyleSheet("font-size:30px;font-weight:900;color:#f13b49;letter-spacing:3px")
        top.addWidget(brand); top.addStretch()
        refresh = self.button("CHECK FOR UPDATES", self.check_updates, secondary=True)
        top.addWidget(refresh); layout.addLayout(top)
        intro = QLabel("GAME LIBRARY"); intro.setStyleSheet("font-size:22px;font-weight:800")
        layout.addWidget(intro)
        self.cards = QVBoxLayout(); self.cards.setSpacing(12); layout.addLayout(self.cards)
        layout.addStretch()
        self.status = QLabel("آماده"); self.status.setObjectName("muted"); layout.addWidget(self.status)
        self.progress = QProgressBar(); self.progress.setValue(0); layout.addWidget(self.progress)
        self.render_cards()
        self.check_updates()

    def button(self, text, action, secondary=False):
        btn = QPushButton(text)
        if secondary:
            btn.setObjectName("secondary")
        btn.clicked.connect(lambda checked=False: action())
        return btn

    def busy(self):
        return self.worker is not None and self.worker.isRunning()

    def render_cards(self):
        while self.cards.count():
            item = self.cards.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for game in self.games:
            panel = QFrame(); panel.setObjectName("panel")
            row = QHBoxLayout(panel); row.setContentsMargins(18, 16, 18, 16)
            info = QVBoxLayout()
            title = QLabel(game["name"]); title.setStyleSheet("font-size:20px;font-weight:800;background:transparent")
            current, latest = installed_version(game), self.latest.get(game["id"])
            state = f"نصب‌شده: {current}" if current else "نصب نشده"
            if current and latest and latest != current:
                state += f"  •  نسخه جدید: {latest}"
            for text in (game.get("description", ""), state):
                label = QLabel(text); label.setObjectName("muted"); info.addWidget(label)
            info.insertWidget(0, title); row.addLayout(info, 1)

            repo = self.button("REPOSITORY", lambda g=game: self.edit_repo(g), secondary=True)
            if not current:
                text = "INSTALL"
            elif latest and latest == current:
                text = "REINSTALL"
            else:
                text = "UPDATE"
            update = self.button(text, lambda g=game: self.update_game(g), secondary=text == "REINSTALL")
            play = self.button("▶ PLAY", lambda g=game: self.play(g))
            play.setVisible(current is not None)
            for btn in (repo, update, play):
                btn.setEnabled(not self.busy())
                row.addWidget(btn)
            self.cards.addWidget(panel)
            play.setVisible(current is not None)

    def check_updates(self):
        if self.checker and self.checker.isRunning():
            return
        self.checker = Checker(self.games)
        self.checker.found.connect(self.on_found)
        self.checker.start()

    def on_found(self, game_id, tag):
        self.latest[game_id] = tag
        self.render_cards()

    def edit_repo(self, game):
        repo, ok = QInputDialog.getText(self, "GitHub Repository", "username/repository:",
                                        QLineEdit.Normal, game.get("repository", ""))
        repo = repo.strip().removeprefix("https://github.com/").strip("/").removesuffix(".git")
        if not ok:
            return
        if repo.count("/") != 1 or " " in repo:
            QMessageBox.warning(self, "Repository", "فرمت باید username/repository باشد.")
            return
        game["repository"] = repo
        save_games(self.games)
        self.latest.pop(game["id"], None)
        self.render_cards()
        self.check_updates()

    def running(self, game):
        process = self.processes.get(game["id"])
        return process is not None and process.poll() is None

    def play(self, game):
        if self.running(game):
            self.status.setText("بازی در حال اجراست.")
            return
        target = INSTALLS / game["install_dir"] / game["executable"]
        command = [str(target)]
        if target.suffix.lower() == ".py":
            python = sys.executable
            if getattr(sys, "frozen", False):
                python = shutil.which("py") or shutil.which("python")
            if not python:
                QMessageBox.critical(self, "خطا", "برای اجرای بازی باید Python نصب باشد.")
                return
            command = [python, str(target)]
        try:
            self.processes[game["id"]] = subprocess.Popen(command, cwd=target.parent)
            self.status.setText(f"{game['name']} اجرا شد.")
        except OSError as e:
            QMessageBox.critical(self, "خطا", str(e))

    def update_game(self, game):
        if self.busy():
            return
        if not configured(game):
            self.edit_repo(game)
            return
        if self.running(game):
            QMessageBox.warning(self, "JANFAZA NETWORK", "قبل از آپدیت، بازی را ببند.")
            return
        self.status.setText("در حال دانلود و نصب...")
        self.progress.setValue(0)
        self.worker = Installer(game)
        self.worker.progress.connect(self.progress.setValue)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.finished.connect(self.render_cards)
        self.worker.start()
        self.render_cards()

    def on_done(self, game_id, tag):
        self.latest[game_id] = tag
        self.status.setText(f"نسخه {tag} با موفقیت نصب شد.")

    def on_failed(self, message):
        self.status.setText("عملیات انجام نشد.")
        QMessageBox.critical(self, "خطا", message)

    def closeEvent(self, event):
        if self.busy():
            self.status.setText("تا پایان نصب صبر کن.")
            event.ignore()
            return
        if self.checker:
            self.checker.wait()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
