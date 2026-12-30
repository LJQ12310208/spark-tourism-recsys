"""临时 HTTPS 入口。固定 Pinggy 公钥，独立临时客户端密钥，不读取个人 SSH 配置。"""
import base64
import hashlib
import re
import subprocess
import tempfile
import threading
from pathlib import Path

HOME = Path(__file__).resolve().parent / "instance" / "classroom"
FINGERPRINT = "nFd5rfJMGuZXvfeRzJ/BtT3TfksAxTWMajcrHRcI7AM"
URL = re.compile(rb"https://[a-z0-9-]{3,63}\.(?:run\.pinggy-free\.link|free\.pinggy\.net)(?=[/\s]|$)")


def open_tunnel(window):
    hosts = Path("backend/pinggy_hosts")
    host, kind, key = hosts.read_text(encoding="ascii").strip().split()
    fingerprint = base64.b64encode(hashlib.sha256(base64.b64decode(key)).digest()).decode().rstrip("=")
    if host != "[a.pinggy.io]:443" or kind != "ssh-rsa" or fingerprint != FINGERPRINT:
        raise ValueError("SSH host key")
    with tempfile.TemporaryDirectory(dir=HOME) as folder:
        identity = str(Path(folder) / "session")
        subprocess.run(["ssh-keygen.exe", "-q", "-t", "ed25519", "-N", "", "-f", identity],
                       creationflags=subprocess.CREATE_NO_WINDOW, check=True)
        command = ["ssh.exe", "-F", "none", "-T", "-p", "443", "-o", "BatchMode=yes",
                   "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=15",
                   "-o", "ServerAliveCountMax=3", "-o", "IdentitiesOnly=yes",
                   "-o", "IdentityAgent=none", "-o", "ExitOnForwardFailure=yes",
                   "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=" + hosts.as_posix(),
                   "-i", identity, "-R", f"0:127.0.0.1:{window.server.effective_port}",
                   "http@a.pinggy.io", "x:https"]
        p = window.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                              stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        if window.stopping:
            p.terminate()
            return
        timer = threading.Timer(45, p.terminate)
        timer.start()
        url = None
        try:
            for line in iter(lambda: p.stdout.readline(4096), b""):
                if url or b"dashboard." in line or b"authenticated" in line:
                    continue
                match = URL.search(line)
                if match:
                    url = match.group().decode("ascii") + "/"
                    timer.cancel()
                    window.root.after(0, window.ready, url)
        finally:
            timer.cancel()
            p.terminate()
            p.wait()
            window.root.after(0, window.disconnected, "隧道已断开" if url else "暂时无法建立隧道")
