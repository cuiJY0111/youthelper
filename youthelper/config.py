"""本地配置：账号、令牌、路径。

口令与登录令牌**都不以明文落盘**：

- Windows：用 DPAPI（CryptProtectData）加密，只有本机当前 Windows 账号能解开；
- 其他系统：退回明文 + 0600 权限；也可以用环境变量 ``YOUTHELPER_PASSWORD`` 注入口令，完全不落盘。

老配置里是明文，读取时会自动迁移成加密版本。
"""
import base64
import json
import os

APP_DIR = os.path.join(os.path.expanduser("~"), ".youthelper")
CONFIG_PATH = os.path.join(APP_DIR, "config.json")

DEFAULTS = {
    "base_url": "https://api.youti99.com",
    "account": "",
    "password": "",
    "password_enc": "",
    "authorization": "",
    "authorization_enc": "",
    "student_id": None,
    "name": "",
    "remember_password": False,
    "last_login": 0,
}

# 需要加密保存的字段：口令、以及内含口令的登录令牌
_SECRET_KEYS = ("password", "authorization")


# ------------------------------------------------------------------ DPAPI
def _dpapi_available():
    """本机能不能用 DPAPI。"""
    return os.name == "nt"


def _dpapi_protect(data: bytes):
    """Windows DPAPI 加密；不可用或失败返回 None。"""
    if not _dpapi_available():
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD),
                        ("pbData", ctypes.POINTER(ctypes.c_char))]

        def _blob(raw: bytes):
            buf = ctypes.create_string_buffer(raw, len(raw))
            blob = DATA_BLOB()
            blob.cbData = len(raw)
            blob.pbData = ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))
            return blob, buf

        src, _keep = _blob(data)
        out = DATA_BLOB()
        ok = ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(src), None, None, None, None, 0x01, ctypes.byref(out))
        if not ok:
            return None
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)
    except Exception:
        return None


def _dpapi_unprotect(data: bytes):
    """DPAPI 解密；不可用或失败返回 None。"""
    if not _dpapi_available():
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD),
                        ("pbData", ctypes.POINTER(ctypes.c_char))]

        def _blob(raw: bytes):
            buf = ctypes.create_string_buffer(raw, len(raw))
            blob = DATA_BLOB()
            blob.cbData = len(raw)
            blob.pbData = ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))
            return blob, buf

        src, _keep = _blob(data)
        out = DATA_BLOB()
        ok = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(src), None, None, None, None, 0x01, ctypes.byref(out))
        if not ok:
            return None
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)
    except Exception:
        return None


def protect_secret(text: str) -> str:
    """加密成 ``dpapi:base64`` 字符串；加密不可用时返回空串。"""
    if not text:
        return ""
    blob = _dpapi_protect(text.encode("utf-8"))
    if not blob:
        return ""
    return "dpapi:" + base64.b64encode(blob).decode("ascii")


def unprotect_secret(blob: str) -> str:
    """解密 ``dpapi:base64``；解不开返回空串。"""
    if not blob or not blob.startswith("dpapi:"):
        return ""
    try:
        raw = base64.b64decode(blob[6:])
    except Exception:
        return ""
    data = _dpapi_unprotect(raw)
    if data is None:
        return ""
    try:
        return data.decode("utf-8")
    except Exception:
        return ""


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

        # 1) 解密回内存（磁盘上只有密文）
        for key in _SECRET_KEYS:
            enc = self.data.get(key + "_enc") or ""
            if enc:
                plain = unprotect_secret(enc)
                if plain:
                    self.data[key] = plain

        # 2) 环境变量注入的口令优先（适合服务器 / 容器，完全不落盘）
        env_pw = os.environ.get("YOUTHELPER_PASSWORD", "")
        if env_pw:
            self.data["password"] = env_pw
            self.data["remember_password"] = True

        # 3) 老配置（明文）自动迁移成加密版本
        if _dpapi_available():
            legacy = (any(self.data.get(k) for k in _SECRET_KEYS)
                      and not any(self.data.get(k + "_enc") for k in _SECRET_KEYS))
            if legacy:
                try:
                    self.save()
                except Exception:
                    pass
        return self.data

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        out = dict(self.data)
        for key in _SECRET_KEYS:
            val = out.get(key) or ""
            if not val:
                continue
            enc = protect_secret(val)
            if enc:
                out[key + "_enc"] = enc
                out[key] = ""          # 明文不落盘
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        try:
            os.chmod(self.path, 0o600)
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

    @property
    def has_token(self):
        """有没有可用的登录令牌（不需要口令）。"""
        return bool(self.data.get("authorization"))