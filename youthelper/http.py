"""HTTP 底层：仅依赖标准库，自带重试 / gzip 解码 / Cookie 罐。"""
import base64
import gzip
import hashlib
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

# 优题网原生 App 的 UA。服务端据此判定"客户端版本"，
# 用浏览器 UA 调用学生端登录会返回"因新版本升级…"，用这个才放行。
APP_UA = "okhttp/3.12.0"

DEFAULT_BASE = "https://api.youti99.com"

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE


class HttpError(Exception):
    """HTTP 层异常。"""


class Http:
    def __init__(self, base=DEFAULT_BASE, ua=BROWSER_UA, timeout=30):
        self.base = base.rstrip("/")
        self.ua = ua
        self.timeout = timeout
        self.cookies = {}
        self.headers = {
            "User-Agent": ua,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip, deflate",
        }

    # ---------------- cookie ----------------
    def _absorb(self, resp):
        hdrs = getattr(resp, "headers", None)
        if hdrs is None:
            return
        getter = getattr(hdrs, "get_all", None)
        raw_list = getter("Set-Cookie") if getter else [hdrs.get("Set-Cookie")]
        for c in raw_list or []:
            kv = c.split(";")[0]
            if "=" in kv:
                k, v = kv.split("=", 1)
                self.cookies[k.strip()] = v.strip()

    def _cookie_header(self):
        return "; ".join(f"{k}={v}" for k, v in self.cookies.items())

    # ---------------- core ----------------
    def request(self, method, path, params=None, data=None, json_body=None,
                headers=None, absolute=False, retries=3):
        url = path if absolute else self.base + path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        body = None
        h = dict(self.headers)
        if json_body is not None:
            body = json.dumps(json_body, ensure_ascii=False).encode()
            h["Content-Type"] = "application/json;charset=UTF-8"
        elif data is not None:
            body = urllib.parse.urlencode(data).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        if self.cookies:
            h["Cookie"] = self._cookie_header()
        if headers:
            h.update(headers)

        last = None
        for attempt in range(retries):
            req = urllib.request.Request(url, data=body, headers=h, method=method)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout, context=_CTX) as r:
                    return self._decode(r.read(), r.headers)
            except urllib.error.HTTPError as e:
                try:
                    self._absorb(e)
                except Exception:
                    pass
                return self._decode(e.read(), e.headers)
            except Exception as e:            # 超时 / 连接重置等瞬时故障
                last = e
                time.sleep(1.0 * (attempt + 1))
        raise HttpError(f"请求失败 {method} {url}: {last}") from last

    @staticmethod
    def _decode(raw, headers):
        enc = (headers.get("Content-Encoding") or "").lower() if headers else ""
        try:
            if enc == "gzip":
                raw = gzip.decompress(raw)
            elif enc == "deflate":
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
        except Exception:
            pass
        return raw.decode("utf-8", "replace")

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, **kw):
        return self.request("POST", path, **kw)

    # ---------------- json helpers ----------------
    def jget(self, path, **kw):
        try:
            return json.loads(self.get(path, **kw))
        except Exception:
            return {"code": -1, "errors": "返回非 JSON"}

    def jpost(self, path, **kw):
        try:
            return json.loads(self.post(path, **kw))
        except Exception:
            return {"code": -1, "errors": "返回非 JSON"}

    # ---------------- auth ----------------
    def set_auth(self, token):
        if token:
            self.headers["Authorization"] = token
        else:
            self.headers.pop("Authorization", None)


def make_token(identity, account, passwd, mode="phone", ts=None):
    """优题网 Authorization 头 = base64(身份:账号:密码:登录方式:时间戳)。"""
    ts = int(ts if ts is not None else time.time())
    raw = f"{identity}:{account}:{passwd}:{mode}:{ts}"
    return base64.b64encode(raw.encode()).decode()


def parse_token(token):
    """解析登录令牌：base64(身份:账号:口令:方式:时间戳) → dict。

    注意：这个「令牌」并不是加密，里面就是明文口令。
    所以拿它和拿口令是一回事，只是少存一个字段而已。
    """
    token = token or ""
    try:
        raw = base64.b64decode(token + "=" * (-len(token) % 4)).decode("utf-8", "replace")
        parts = raw.split(":")
        if len(parts) < 4:
            return {}
        return {
            "identity": parts[0],
            "account": parts[1],
            "passwd": parts[2],
            "mode": parts[3],
            "ts": parts[4] if len(parts) > 4 else "",
        }
    except Exception:
        return {}


def show_signature(paper_id, identity="show", ts=None):
    """公开试卷预览签名：message = md5('youti' + identity + 时间戳毫秒)。"""
    ts = int(ts if ts is not None else time.time() * 1000)
    msg = hashlib.md5(f"youti{identity}{ts}".encode()).hexdigest()
    return {"identity": identity, "time": ts, "message": msg, "paper_id": paper_id}
