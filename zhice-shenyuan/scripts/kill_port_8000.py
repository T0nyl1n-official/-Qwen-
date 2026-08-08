"""彻底停止占用 8000 端口的所有进程（包括子进程）。"""
import socket
import sys
import time

import psutil


def main() -> int:
    port = 8000
    killed = []

    # 找到所有监听 8000 端口的进程
    for conn in psutil.net_connections():
        if conn.laddr.port == port and conn.status == "LISTEN":
            pid = conn.pid
            if pid and pid not in killed:
                try:
                    p = psutil.Process(pid)
                    print(f"[FOUND] PID={pid} name={p.name()} cmdline={' '.join(p.cmdline()[:5])}")
                    # 先停止子进程
                    for child in p.children(recursive=True):
                        print(f"  [CHILD] PID={child.pid} name={child.name()}")
                        child.terminate()
                    p.terminate()
                    killed.append(pid)
                except psutil.NoSuchProcess:
                    pass

    if not killed:
        # 可能是 uvicorn 主进程已死但端口未释放，用 psutil 找所有 uvicorn 进程
        for p in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                cmdline = " ".join(p.info.get("cmdline") or [])
                if "uvicorn" in cmdline or "app.main:app" in cmdline:
                    print(f"[FOUND-UVICORN] PID={p.pid} cmd={cmdline[:80]}")
                    p.terminate()
                    killed.append(p.pid)
            except psutil.NoSuchProcess:
                pass

    if not killed:
        print("[INFO] 未找到占用 8000 的进程")
        return 0

    # 等待终止
    time.sleep(3)

    # 强制杀仍存活的
    for pid in killed:
        try:
            p = psutil.Process(pid)
            if p.is_running():
                print(f"[FORCE-KILL] PID={pid}")
                p.kill()
        except psutil.NoSuchProcess:
            pass

    time.sleep(2)

    # 验证端口释放
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = s.connect_ex(("127.0.0.1", port))
    s.close()
    if result == 0:
        print("[ERROR] 端口 8000 仍被占用")
        return 1
    print(f"[OK] 已停止 {len(killed)} 个进程，端口 8000 已释放")
    return 0


if __name__ == "__main__":
    sys.exit(main())
