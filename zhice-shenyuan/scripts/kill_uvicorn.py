"""查找并停止所有 uvicorn 进程。"""
import subprocess
import sys


def main() -> int:
    try:
        import psutil
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "psutil"], check=True)
        import psutil

    killed = 0
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmdline = p.info.get("cmdline") or []
            cmdline_str = " ".join(str(c) for c in cmdline)
            if "uvicorn" in cmdline_str or ("python" in (p.info.get("name") or "").lower()
                                            and "app.main:app" in cmdline_str):
                print(f"[KILL] PID={p.pid} name={p.info.get('name')} cmd={cmdline_str[:80]}")
                p.terminate()
                killed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if killed == 0:
        print("[INFO] 未找到 uvicorn 进程")
    else:
        print(f"[OK] 已停止 {killed} 个进程")

    # 等待端口释放
    import time
    time.sleep(2)

    # 验证端口
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = s.connect_ex(("127.0.0.1", 8000))
    s.close()
    if result == 0:
        print("[WARN] 端口 8000 仍被占用")
        return 1
    print("[OK] 端口 8000 已释放")
    return 0


if __name__ == "__main__":
    sys.exit(main())
