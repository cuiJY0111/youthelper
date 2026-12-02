"""桌面版启动器：单实例、自动选端口、无控制台窗口、崩溃弹窗。

打包成 exe 后由 `desktop.py`（项目根目录）调用；源码运行时也能用。
"""
import json
import os
import socket
import sys
import threading
import time
import traceback

from .config import APP_DIR

IS_WIN = sys.platform.startswith("win")
MUTEX_NAME = "Global\\YouTiHelperSingleInstance"
INSTANCE_FILE = os.path.join(APP_DIR, "instance.json")
LOG_FILE = os.path.join(APP_DIR, "youthelper.log")

# 依次尝试的端口；0 = 让系统随机分配一个空闲端口
PREFERRED_PORTS = (8770, 8771, 8772, 0)


# --------------------------------------------------------------------- 日志
def log(msg):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except OSError:
        pass


def show_message(title, text, icon=0x40):
    """无控制台模式下用系统弹窗说话（0x40 = 信息，0x10 = 错误）。"""
    log(f"{title}: {text}")
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, icon)
            return
        except Exception:
            pass
    try:
        print(f"\n[{title}] {text}\n", file=sys.stderr)
    except Exception:
        pass


def run_selftest():
    """跑一遍自检：结果写日志并弹窗。

    打包后的 exe 是 --windowed 的，没有控制台可看，自检结果只能这样呈现；
    同时也是「这台电脑上语音功能到底能不能用」的最直接验证。
    """
    import contextlib
    import io

    buf = io.StringIO()
    code = 0
    try:
        from . import selftest as st

        names = sorted(n for n in dir(st) if n.startswith("test_"))
        with contextlib.redirect_stdout(buf):
            for name in names:
                # 一个用例崩了不影响后面的，崩了的单独记一条
                try:
                    getattr(st, name)()
                except Exception as e:
                    code = 1
                    print("  FAIL %s 崩了：%s: %s" % (name, type(e).__name__, e))
                    log(traceback.format_exc())
            code = code or (1 if st.FAILS else 0)
    except Exception:
        log(traceback.format_exc())
        code = 1
    text = buf.getvalue()
    log("自检输出：\n" + text)
    body = ("全部通过。" if code == 0 else "有失败项，详情见下：") + "\n\n" + text[-1800:]
    show_message("优题助手自检", body, 0x40 if code == 0 else 0x10)
    return code


def show_error(title, text):
    """无控制台模式下用系统弹窗报错。"""
    log(f"ERROR {title}: {text}")
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
            return
        except Exception:
            pass
    try:
        print(f"\n[{title}] {text}\n", file=sys.stderr)
    except Exception:
        pass


# ----------------------------------------------------------------- 单实例
def _win_mutex():
    """返回 (句柄, 是否首次获得)。非 Windows 返回 (None, True)。"""
    if not IS_WIN:
        return None, True
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = wintypes.HANDLE
        k32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
        handle = k32.CreateMutexW(None, False, MUTEX_NAME)
        if not handle:
            return None, True
        already = ctypes.get_last_error() == 183      # ERROR_ALREADY_EXISTS
        return handle, (not already)
    except Exception:
        return None, True


def read_instance():
    try:
        with open(INSTANCE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def write_instance(url, port):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(INSTANCE_FILE, "w", encoding="utf-8") as f:
            json.dump({"url": url, "port": port, "pid": os.getpid(),
                       "started": time.time()}, f)
    except OSError:
        pass


def clear_instance():
    try:
        os.remove(INSTANCE_FILE)
    except OSError:
        pass


def alive(pid):
    """进程是否还活着。

    Windows 上 os.kill(pid, 0) 的语义并不可靠（可能抛 PermissionError，
    也会被 PID 复用骗过），所以改用 OpenProcess + GetExitCodeProcess。
    """
    if not pid:
        return False
    if IS_WIN:
        try:
            import ctypes
            from ctypes import wintypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
            k32.GetExitCodeProcess.argtypes = (wintypes.HANDLE,
                                               ctypes.POINTER(wintypes.DWORD))
            k32.CloseHandle.argtypes = (wintypes.HANDLE,)
            h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                return False
            try:
                code = wintypes.DWORD()
                if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                    return code.value == STILL_ACTIVE
                return False
            finally:
                k32.CloseHandle(h)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        return False


# ----------------------------------------------------------------- 选端口
def pick_port(host="127.0.0.1"):
    for p in PREFERRED_PORTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            # Unix 上 SO_REUSEADDR 允许绑定 TIME_WAIT 的端口；Windows 上语义相反，
            # 会让「已被占用」的端口也绑成功（反而抢到别人的端口），所以不设。
            if not IS_WIN:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, p))
            s.close()
            return p
        except OSError:
            s.close()
            continue
    return 0


# ----------------------------------------------------------------- 端口探针
def _http_get(url, timeout=1.5):
    """轻量 HTTP GET，失败返回 None（只用标准库，不新增依赖）。"""
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def probe_instance(port, host="127.0.0.1"):
    """探测端口上是否已有本程序的实例在跑；是则返回其信息，否则 None。

    这是单实例判定的权威依据：只要 /api/ping 应答了本程序的标识，
    就说明确实有一个实例在服务 —— 不像 PID 那样会被 PID 复用骗过去。
    """
    body = _http_get(f"http://{host}:{port}/api/ping")
    if not body:
        return None
    try:
        data = json.loads(body)
    except Exception:
        return None
    if isinstance(data, dict) and data.get("app") == "youthelper":
        return data
    return None


# --------------------------------------------------------------------- 主体
def launch(host="127.0.0.1", port=None, open_browser=True, quiet=False, token=None):
    """启动本地服务并打开浏览器。返回退出码。"""
    import webbrowser

    from .webapp import serve

    # ── 1. 端口探测：已经有实例在跑就只唤起浏览器 ──────────────
    candidates = [port] if port else [p for p in PREFERRED_PORTS if p]
    for p in candidates:
        info = probe_instance(p, host)
        if info:
            url = f"http://{host}:{p}/"
            log(f"已在运行（端口 {p}，pid={info.get('pid')}），直接打开 {url}")
            if open_browser:
                webbrowser.open(url)
            return 0

    # ── 2. 互斥锁：防止两个实例同时抢同一个端口 ────────────────
    mutex, first = _win_mutex()
    if not first:
        # 锁在别人手里但端口探不到，可能刚刚才起来，再探一次
        for p in candidates:
            info = probe_instance(p, host)
            if info:
                url = f"http://{host}:{p}/"
                log(f"已在运行（端口 {p}），直接打开 {url}")
                if open_browser:
                    webbrowser.open(url)
                return 0
        log("发现残留实例记录，继续启动")

    if port is None:
        port = pick_port(host)
    url = f"http://{host}:{port}/"
    write_instance(url, port)
    log(f"启动 {url} (pid={os.getpid()})")

    try:
        serve(host=host, port=port, open_browser=open_browser, token=token)
    except OSError as e:
        show_error("优题助手启动失败", f"无法监听 {url}\n\n{e}\n\n"
                                     f"请换一个端口重试，或关闭占用该端口的程序。")
        clear_instance()
        return 2
    except Exception:
        detail = traceback.format_exc()
        log(detail)
        show_error("优题助手意外退出", detail[-1500:])
        clear_instance()
        return 1
    finally:
        clear_instance()
    return 0
