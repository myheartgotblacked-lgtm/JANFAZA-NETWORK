import sys, json, os, zipfile, shutil, urllib.request, urllib.error, hashlib
from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QMessageBox, QProgressBar, QLineEdit, QFileDialog)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
GAMES = DATA / "games.json"
INSTALLS = ROOT / "Games"

DEFAULT_GAMES = [{
    "id": "dead-signal",
    "name": "DEAD SIGNAL",
    "description": "10-player survival multiplayer prototype",
    "repository": "YOUR_GITHUB_USERNAME/dead-signal",
    "asset_name": "dead-signal-windows.zip",
    "install_dir": "DeadSignal",
    "executable": "dead_signal.py"
}]

def load_games():
    DATA.mkdir(exist_ok=True)
    if not GAMES.exists():
        GAMES.write_text(json.dumps(DEFAULT_GAMES, indent=2), encoding="utf-8")
    try:
        return json.loads(GAMES.read_text(encoding="utf-8"))
    except Exception:
        return DEFAULT_GAMES

class Worker(QThread):
    progress = Signal(int)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, repo, asset_name, install_dir):
        super().__init__()
        self.repo, self.asset_name, self.install_dir = repo, asset_name, install_dir

    def run(self):
        try:
            if "YOUR_GITHUB_USERNAME" in self.repo or "/" not in self.repo:
                raise RuntimeError("ابتدا repository را در data/games.json با آدرس واقعی GitHub جایگزین کن.")
            api = f"https://api.github.com/repos/{self.repo}/releases/latest"
            req = urllib.request.Request(api, headers={"User-Agent": "JANFAZA-NETWORK/1.0", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=25) as r:
                release = json.loads(r.read().decode("utf-8"))
            assets = release.get("assets", [])
            asset = next((a for a in assets if a.get("name") == self.asset_name), None)
            if not asset:
                available = ", ".join(a.get("name", "") for a in assets) or "هیچ فایل ضمیمه‌ای وجود ندارد"
                raise RuntimeError(f"فایل {self.asset_name} در Release پیدا نشد. فایل‌های موجود: {available}")
            url = asset["browser_download_url"]
            target_zip = ROOT / "downloads" / self.asset_name
            target_zip.parent.mkdir(exist_ok=True)
            req = urllib.request.Request(url, headers={"User-Agent": "JANFAZA-NETWORK/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r, open(target_zip, "wb") as f:
                total = int(r.headers.get("Content-Length", "0"))
                done = 0
                while True:
                    chunk = r.read(1024 * 256)
                    if not chunk: break
                    f.write(chunk); done += len(chunk)
                    if total: self.progress.emit(min(100, int(done * 100 / total)))
            # Validate archive paths before extracting (Zip Slip protection).
            install = INSTALLS / self.install_dir
            temp = INSTALLS / (self.install_dir + "_staging")
            if temp.exists(): shutil.rmtree(temp)
            temp.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(target_zip) as z:
                for info in z.infolist():
                    dest = (temp / info.filename).resolve()
                    if not str(dest).startswith(str(temp.resolve()) + os.sep) and dest != temp.resolve():
                        raise RuntimeError("آرشیو شامل مسیر غیرمجاز است.")
                z.extractall(temp)
            backup = INSTALLS / (self.install_dir + "_backup")
            if backup.exists(): shutil.rmtree(backup)
            if install.exists(): install.rename(backup)
            temp.rename(install)
            if backup.exists(): shutil.rmtree(backup)
            self.progress.emit(100)
            self.done.emit(f"دانلود و نصب نسخه {release.get('tag_name', 'latest')} با موفقیت انجام شد.")
        except urllib.error.HTTPError as e:
            self.failed.emit(f"خطای GitHub: HTTP {e.code}")
        except Exception as e:
            self.failed.emit(str(e))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("JANFAZA NETWORK")
        self.resize(920, 620)
        self.setMinimumSize(760, 520)
        self.games = load_games()
        self.worker = None
        self.setStyleSheet("""
            QMainWindow, QWidget { background:#0b0d12; color:#f1f3f7; font-family:Segoe UI; }
            QLabel#muted { color:#9aa3b2; }
            QFrame#panel { background:#151923; border:1px solid #272e3c; border-radius:14px; }
            QPushButton { background:#d92735; color:white; border:0; border-radius:9px; padding:11px 18px; font-weight:700; }
            QPushButton:hover { background:#f13b49; }
            QPushButton:disabled { background:#454b57; color:#b8bdc7; }
            QLineEdit { background:#0e121a; border:1px solid #343c4b; border-radius:8px; padding:10px; color:white; }
            QProgressBar { background:#252b36; border:0; border-radius:6px; height:12px; text-align:center; }
            QProgressBar::chunk { background:#e33140; border-radius:6px; }
        """)
        root = QWidget(); self.setCentralWidget(root)
        layout = QVBoxLayout(root); layout.setContentsMargins(28,24,28,24); layout.setSpacing(18)
        top = QHBoxLayout()
        brand = QLabel("JANFAZA"); brand.setStyleSheet("font-size:30px;font-weight:900;color:#f13b49;letter-spacing:3px")
        top.addWidget(brand); top.addStretch()
        tag = QLabel("NETWORK  /  GAME DISTRIBUTION"); tag.setObjectName("muted")
        top.addWidget(tag); layout.addLayout(top)
        intro = QLabel("GAME LIBRARY"); intro.setStyleSheet("font-size:22px;font-weight:800")
        layout.addWidget(intro)
        self.cards = QVBoxLayout(); self.cards.setSpacing(12); layout.addLayout(self.cards)
        self.status = QLabel("برای دریافت نسخه جدید، بازی را انتخاب کن.")
        self.status.setObjectName("muted"); layout.addWidget(self.status)
        self.progress = QProgressBar(); self.progress.setValue(0); layout.addWidget(self.progress)
        bottom = QHBoxLayout()
        self.repo_edit = QLineEdit()
        self.repo_edit.setPlaceholderText("GitHub repository: username/dead-signal")
        self.save_btn = QPushButton("SAVE REPOSITORY")
        self.save_btn.clicked.connect(self.save_repo)
        bottom.addWidget(self.repo_edit, 1); bottom.addWidget(self.save_btn)
        layout.addLayout(bottom)
        self.render_cards()

    def render_cards(self):
        while self.cards.count():
            item = self.cards.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        for game in self.games:
            panel = QFrame(); panel.setObjectName("panel")
            row = QHBoxLayout(panel); row.setContentsMargins(18,16,18,16)
            info = QVBoxLayout()
            title = QLabel(game["name"]); title.setStyleSheet("font-size:20px;font-weight:800")
            desc = QLabel(game.get("description","")); desc.setObjectName("muted")
            info.addWidget(title); info.addWidget(desc); row.addLayout(info,1)
            repo = QLabel(game.get("repository","")); repo.setObjectName("muted"); row.addWidget(repo)
            btn = QPushButton("DOWNLOAD / UPDATE")
            btn.clicked.connect(lambda checked=False, g=game: self.update_game(g))
            row.addWidget(btn)
            self.cards.addWidget(panel)
            self.repo_edit.setText(game.get("repository",""))

    def save_repo(self):
        repo = self.repo_edit.text().strip()
        if "/" not in repo or " " in repo:
            QMessageBox.warning(self, "Repository", "فرمت باید username/repository باشد.")
            return
        self.games[0]["repository"] = repo
        GAMES.write_text(json.dumps(self.games, indent=2), encoding="utf-8")
        self.status.setText("آدرس مخزن ذخیره شد.")
        self.render_cards()

    def update_game(self, game):
        self.status.setText("در حال بررسی GitHub Releases و دانلود...")
        self.progress.setValue(0)
        self.worker = Worker(game["repository"], game["asset_name"], game["install_dir"])
        self.worker.progress.connect(self.progress.setValue)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

    def on_done(self, message):
        self.status.setText(message)
        QMessageBox.information(self, "JANFAZA NETWORK", message)

    def on_failed(self, message):
        self.status.setText("عملیات انجام نشد.")
        QMessageBox.critical(self, "خطا", message)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow(); window.show()
    sys.exit(app.exec())
