from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import threading
import webbrowser

import uvicorn

from .config import APP_NAME, APP_VERSION, DATA_DIR, ROOT
from .db import get_settings, init_db


def find_free_port(preferred: int) -> int:
    for port in range(preferred, preferred + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except (OSError, OverflowError):
                continue
            return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _desktop_icon_path():
    candidates = (
        ROOT / "assets" / "examsaver.png",
        ROOT / "packaging" / "assets" / "examsaver.png",
    )
    return next((path for path in candidates if path.is_file()), None)


def _open_data_dir() -> None:
    try:
        if sys.platform == "win32":
            os.startfile(str(DATA_DIR))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(DATA_DIR)])
        else:
            subprocess.Popen(["xdg-open", str(DATA_DIR)])
    except Exception:
        pass


def _run_desktop(app, host: str, port: int, url: str, auto_open: bool) -> None:
    import tkinter as tk

    root = tk.Tk()
    root.title(f"{APP_NAME} {APP_VERSION}")
    root.configure(bg="#f7f4ed")
    root.resizable(False, False)
    icon_path = _desktop_icon_path()
    if icon_path:
        try:
            icon_image = tk.PhotoImage(file=str(icon_path))
            root.iconphoto(True, icon_image)
            root._examsaver_icon = icon_image
        except Exception:
            pass

    frame = tk.Frame(root, bg="#f7f4ed", padx=24, pady=20)
    frame.pack(fill="both", expand=True)
    tk.Label(
        frame,
        text=APP_NAME,
        bg="#f7f4ed",
        fg="#1f1d19",
        font=("Helvetica", 22, "bold"),
        anchor="w",
    ).pack(fill="x")
    tk.Label(
        frame,
        text="本地学习空间正在运行",
        bg="#f7f4ed",
        fg="#5e5a51",
        font=("Helvetica", 11),
        anchor="w",
    ).pack(fill="x", pady=(2, 14))

    url_var = tk.StringVar(value=url)
    entry = tk.Entry(
        frame,
        textvariable=url_var,
        state="readonly",
        readonlybackground="#fffdf8",
        fg="#4a463e",
        relief="flat",
        highlightthickness=1,
        highlightbackground="#e3ded2",
        highlightcolor="#e3ded2",
        font=("Helvetica", 11),
    )
    entry.pack(fill="x", ipady=6)

    actions = tk.Frame(frame, bg="#f7f4ed")
    actions.pack(fill="x", pady=(16, 0))

    def open_browser() -> None:
        webbrowser.open(url)

    def close() -> None:
        root.destroy()

    tk.Button(
        actions,
        text="打开浏览器",
        command=open_browser,
        bg="#ad5233",
        fg="#fffdf8",
        activebackground="#8e3f26",
        activeforeground="#fffdf8",
        relief="flat",
        padx=14,
        pady=6,
        cursor="hand2",
    ).pack(side="left")
    tk.Button(
        actions,
        text="打开数据目录",
        command=_open_data_dir,
        bg="#ece7dc",
        fg="#1f1d19",
        activebackground="#e3ded2",
        relief="flat",
        padx=12,
        pady=6,
    ).pack(side="left", padx=(8, 0))
    tk.Button(
        actions,
        text="退出",
        command=close,
        bg="#f7f4ed",
        fg="#5e5a51",
        activebackground="#ece7dc",
        relief="flat",
        padx=10,
        pady=6,
    ).pack(side="right")

    root.update_idletasks()
    width, height = 500, 218
    x = max(0, (root.winfo_screenwidth() - width) // 2)
    y = max(0, (root.winfo_screenheight() - height) // 2)
    root.geometry(f"{width}x{height}+{x}+{y}")

    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="examsaver-server", daemon=True)
    thread.start()

    if auto_open:
        root.after(900, open_browser)

    root.protocol("WM_DELETE_WINDOW", close)
    try:
        root.mainloop()
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def main() -> None:
    # Windowed PyInstaller builds can start with stdout/stderr set to None.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")

    parser = argparse.ArgumentParser(description=f"{APP_NAME} local study tutor")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Preferred port (defaults to the setting, then 5000).",
    )
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--reload", action="store_true")
    parser.add_argument(
        "--desktop",
        action="store_true",
        help="Open a small control window instead of running in a terminal.",
    )
    args = parser.parse_args()

    init_db()
    settings = get_settings()
    preferred = args.port or int(os.environ.get("EXAMSAVER_PORT") or 0)
    if not preferred:
        preferred = int(settings.get("server_port") or 5000)
    preferred = max(1024, min(65535, preferred))
    port = find_free_port(preferred)
    url = f"http://{args.host}:{port}"

    print(f"\n{APP_NAME} {APP_VERSION}")
    print(f"本地地址: {url}")
    if port != preferred:
        print(f"端口 {preferred} 被占用，已自动切换到 {port}。")
    print(f"数据目录: {DATA_DIR}")
    print("按 Ctrl+C 退出\n")

    if args.desktop and not args.reload:
        from .app import app

        try:
            _run_desktop(app, args.host, port, url, not args.no_browser)
        except Exception as exc:
            print(f"桌面窗口启动失败，改用浏览器模式：{exc}", file=sys.stderr)
            if not args.no_browser:
                threading.Timer(1.0, lambda: webbrowser.open(url)).start()
            uvicorn.run(app, host=args.host, port=port, log_level="info")
        return

    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    if args.reload:
        uvicorn.run("examsaver.app:app", host=args.host, port=port, reload=True)
    else:
        from .app import app

        uvicorn.run(app, host=args.host, port=port, log_level="info")


if __name__ == "__main__":
    main()
