"""Windows desktop shell (Edge WebView2) for AI Fitness Coach.

Starts the local FastAPI/uvicorn server in the background, opens the Arabic RTL
interface inside a native desktop window, and immediately shuts down the server
when the window is closed.
"""

from __future__ import annotations

import ctypes
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_ERROR_ALREADY_EXISTS = 183
_CREATE_NO_WINDOW = 0x08000000
_SW_RESTORE = 9

BASE_DIR = Path(__file__).resolve().parent
RUNS_DIR = BASE_DIR / "runs"


@dataclass(frozen=True)
class DesktopConfig:
    host: str
    port: int
    api_url: str
    title: str
    mutex_name: str
    startup_timeout: float
    runs_dir: Path


def load_desktop_config() -> DesktopConfig:
    host = os.getenv("COACH_HOST", "127.0.0.1").strip() or "127.0.0.1"
    raw_port = os.getenv("COACH_PORT", "8010").strip()
    try:
        port = max(1, min(65535, int(raw_port)))
    except ValueError:
        port = 8010
    raw_api = os.getenv("COACH_API", "").strip().rstrip("/")
    api_url = raw_api or f"http://{host}:{port}"
    return DesktopConfig(
        host=host,
        port=port,
        api_url=api_url,
        title="المدرّب الرياضي الذكي — AI Fitness Coach",
        mutex_name="Local\\AIFitnessCoachDesktopMutex",
        startup_timeout=30.0,
        runs_dir=RUNS_DIR,
    )


def _ensure_stdio_streams() -> None:
    """Ensure sys.stdout/sys.stderr are never None under pythonw.exe."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def configure_desktop_logger(data_dir: Path) -> logging.Logger:
    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = data_dir / "desktop.log"
    logger = logging.getLogger("ai_fitness_coach.desktop")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    resolved_target = str(log_path.resolve())
    for existing in list(logger.handlers):
        if isinstance(existing, RotatingFileHandler) and getattr(existing, "baseFilename", None) == resolved_target:
            return logger
        logger.removeHandler(existing)
        try:
            existing.close()
        except Exception:
            pass

    handler = RotatingFileHandler(
        log_path,
        maxBytes=1_048_576,
        backupCount=2,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
    return logger


class SingleInstanceGuard:
    """Prevent duplicate desktop windows using a Windows named Mutex."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._handle: Any = None
        self._lock_fh: Any = None
        self._acquired = False

    def acquire(self) -> bool:
        if self._acquired:
            return True
        if os.name == "nt":
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.CreateMutexW(None, False, self.name)
            if not handle:
                return False
            if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
                kernel32.CloseHandle(handle)
                return False
            self._handle = handle
            self._acquired = True
            return True

        safe_name = "".join(c if c.isalnum() or c in "-_." else "_" for c in self.name)
        lock_path = Path(tempfile.gettempdir()) / f"{safe_name}.lock"
        fh = lock_path.open("a+", encoding="utf-8")
        try:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        self._lock_fh = fh
        self._acquired = True
        return True

    def release(self) -> None:
        if not self._acquired:
            return
        self._acquired = False
        if self._handle is not None and os.name == "nt":
            try:
                ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(self._handle)
            except Exception:
                pass
            self._handle = None
        if self._lock_fh is not None:
            try:
                import fcntl

                fcntl.flock(self._lock_fh.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                self._lock_fh.close()
            except Exception:
                pass
            self._lock_fh = None


def focus_existing_window(title: str) -> bool:
    if os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return False
        user32.ShowWindow(hwnd, _SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _show_error(title: str, message: str) -> None:
    if os.name == "nt":
        try:
            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10 | 0x40000)
            return
        except Exception:
            pass
    print(f"{title}: {message}", file=sys.stderr)


class ServerController:
    """Attach to an existing FastAPI server or launch and manage a local uvicorn instance."""

    def __init__(self, config: DesktopConfig, logger: logging.Logger | None = None) -> None:
        self.config = config
        self._logger = logger
        self.proc: subprocess.Popen[Any] | None = None
        self.owns_server = False
        self._log_fh: Any = None
        self._stopped = False

    def _log(self, level: int, msg: str, *args: Any) -> None:
        if self._logger is not None:
            self._logger.log(level, msg, *args)

    def _server_python_executable(self) -> str:
        venv_py = BASE_DIR / ".venv" / "Scripts" / "python.exe"
        if venv_py.is_file():
            return str(venv_py)
        exe = Path(sys.executable)
        if os.name == "nt" and exe.name.lower() == "pythonw.exe":
            sibling = exe.with_name("python.exe")
            if sibling.is_file():
                return str(sibling)
        return str(exe)

    def is_healthy(self, timeout: float = 1.0) -> bool:
        try:
            with urllib.request.urlopen(f"{self.config.api_url}/api/health", timeout=timeout) as resp:
                if resp.status != 200:
                    return False
                data = json.loads(resp.read().decode("utf-8"))
                return isinstance(data, dict) and data.get("status") == "ok"
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return False

    def ensure_running(self) -> bool:
        if self.is_healthy(timeout=1.2):
            self.owns_server = False
            self._log(logging.INFO, "Reusing existing healthy server at %s", self.config.api_url)
            return True

        self.config.runs_dir.mkdir(parents=True, exist_ok=True)
        log_path = self.config.runs_dir / "desktop_server.log"
        self._log_fh = log_path.open("a", encoding="utf-8")

        cmd = [
            self._server_python_executable(),
            "-m",
            "uvicorn",
            "app:app",
            "--host",
            self.config.host,
            "--port",
            str(self.config.port),
        ]
        self._log(logging.INFO, "Starting local server: %s", " ".join(cmd))

        popen_kwargs: dict[str, Any] = {
            "cwd": str(BASE_DIR),
            "stdout": self._log_fh,
            "stderr": subprocess.STDOUT,
            "stdin": subprocess.DEVNULL,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = _CREATE_NO_WINDOW

        try:
            self.proc = subprocess.Popen(cmd, **popen_kwargs)
        except Exception as exc:
            self._log(logging.ERROR, "Failed to spawn local server: %s", exc)
            self._close_log()
            return False
        self.owns_server = True

        deadline = time.monotonic() + self.config.startup_timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                self._log(
                    logging.ERROR,
                    "Local server exited prematurely with code %s (see %s)",
                    self.proc.returncode,
                    log_path,
                )
                self._close_log()
                return False
            if self.is_healthy(timeout=0.8):
                self._log(logging.INFO, "Local server is healthy at %s", self.config.api_url)
                return True
            time.sleep(0.35)

        self._log(
            logging.ERROR,
            "Timed out after %.1fs waiting for %s/api/health (see %s)",
            self.config.startup_timeout,
            self.config.api_url,
            log_path,
        )
        return False

    def shutdown(self, wait_timeout: float = 5.0) -> None:
        if self._stopped:
            return
        self._stopped = True

        self._log(logging.INFO, "Shutting down server (owns_server=%s)...", self.owns_server)
        http_ok = False
        try:
            req = urllib.request.Request(
                f"{self.config.api_url}/api/server/shutdown",
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                http_ok = resp.status == 200
        except Exception:
            http_ok = False

        if self.owns_server and self.proc is not None:
            try:
                if self.proc.poll() is None:
                    self.proc.wait(timeout=wait_timeout if http_ok else 1.5)
            except Exception:
                pass
            if self.proc.poll() is None:
                try:
                    if os.name == "nt":
                        subprocess.run(
                            ["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=_CREATE_NO_WINDOW,
                            check=False,
                        )
                    else:
                        self.proc.terminate()
                        self.proc.wait(timeout=3.0)
                except Exception:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
            self.proc = None

        self._close_log()
        self._log(logging.INFO, "Server shutdown complete.")

    def _close_log(self) -> None:
        if self._log_fh is not None:
            try:
                self._log_fh.close()
            except Exception:
                pass
            self._log_fh = None


def main() -> int:
    _ensure_stdio_streams()
    config = load_desktop_config()
    logger = configure_desktop_logger(config.runs_dir)

    guard = SingleInstanceGuard(config.mutex_name)
    if not guard.acquire():
        logger.info("Another desktop instance is already running; focusing it.")
        focus_existing_window(config.title)
        return 0

    server = ServerController(config, logger=logger)
    try:
        try:
            import webview
        except ImportError as exc:
            logger.error("pywebview is not installed: %s", exc)
            _show_error(
                config.title,
                "مكتبة pywebview غير مثبتة.\n"
                "شغّل الأمر التالي داخل .venv:\n"
                "pip install -r requirements-desktop.txt",
            )
            return 1

        if not server.ensure_running():
            _show_error(
                config.title,
                "تعذر تشغيل السيرفر المحلي.\n"
                f"راجع ملف السجل: {config.runs_dir / 'desktop_server.log'}",
            )
            return 1

        window = webview.create_window(
            title=config.title,
            url=config.api_url,
            width=1280,
            height=820,
            min_size=(960, 640),
            text_select=True,
        )
        window.events.closed += lambda: server.shutdown()

        logger.info("Opening WebView2 window for %s", config.api_url)
        webview.start(gui="edgechromium")
        return 0
    except Exception as exc:
        logger.exception("Unhandled desktop shell error: %s", exc)
        _show_error(config.title, f"حدث خطأ في تطبيق سطح المكتب:\n{exc}")
        return 1
    finally:
        server.shutdown()
        guard.release()


if __name__ == "__main__":
    raise SystemExit(main())
