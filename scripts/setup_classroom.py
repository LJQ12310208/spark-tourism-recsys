"""为新的演示电脑准备配对文件。不会替换已有密钥或覆盖不同的配对。"""
import hashlib
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "backend" / "instance" / "classroom"
DEVICE = ROOT / "deploy" / "workbuddy" / "device.sha256"


def main():
    LOCAL.mkdir(parents=True, exist_ok=True)
    key = LOCAL / "workbuddy.key"
    if not key.exists():
        if DEVICE.exists():
            raise SystemExit("已有配对指纹，请从本机安全备份恢复对应密钥。")
        with key.open("x", encoding="ascii") as f:
            f.write(secrets.token_urlsafe(48))
    secret = key.read_text(encoding="ascii").strip()
    if len(secret) < 32:
        raise SystemExit("已有配对密钥格式错误，请检查本机备份。")
    digest = hashlib.sha256(secret.encode("ascii")).hexdigest()
    if DEVICE.exists():
        if DEVICE.read_text().strip() != digest:
            raise SystemExit("已有配对指纹与本机密钥不一致，未覆盖。")
    else:
        with DEVICE.open("x", encoding="ascii") as f:
            f.write(digest)
    print("配对文件已就绪。只将 deploy/workbuddy 目录发布到 WorkBuddy。")
    print("请把固定班级入口网址保存到", LOCAL / "workbuddy.url")


if __name__ == "__main__":
    main()
