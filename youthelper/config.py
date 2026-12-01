"""本地配置：账号、令牌、路径。"""
import json
import os

APP_DIR = os.path.join(os.path.expanduser("~"), ".youthelper")
CONFIG_PATH = os.path.join(APP_DIR, "config.json")

DEFAULTS = {
    "base_url": "https://api.youti99.com",
    "account": "",
    "password": "",
    "authorization": "",
    "student_id": None,
    "name": "",
    "remember_password": False,
    "last_login": 0,
}


class Config:
    def __init__(self, path=None):
        if path:
            self.path = path
        else:
            home = os.environ.get("YOUTHELPER_HOME")
            self.path = os.path.join(home, "config.json") if home else CONFIG_PATH
        self.data = dict(DEFAULTS)
        self.load()

    # ------------------------------------------------------------------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self.data.update(loaded)
        except FileNotFoundError:
            pass
        except Exception:
            pass
        return self.data

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        try:
            os.chmod(self.path, 0o600)       # 含口令，避免同机其他用户读取
        except OSError:
            pass
        return self.path

    # ------------------------------------------------------------------
    def __getitem__(self, k):
        return self.data.get(k)

    def __setitem__(self, k, v):
        self.data[k] = v

    def get(self, k, default=None):
        return self.data.get(k, default)

    @property
    def has_account(self):
        return bool(self.data.get("account"))

    @property
    def can_auto_login(self):
        return bool(self.data.get("account")) and bool(self.data.get("password"))
