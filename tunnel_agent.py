#!/usr/bin/env python3
"""localhost.run tunneli + WEBAPP_URL ni avtomatik yangilash.

Ishga tushirish: ./tunnel.sh (yoki alohida terminalda shu fayl).
Tunnel uzilsa qayta ulanadi; yangi https://....lhr.life manzilini
.env dagi WEBAPP_URL ga yozadi. Server 3 soniya ichida uni o'qib,
bot menyusidagi "Ilova" tugmasini yangilaydi.
"""
from __future__ import annotations

import re
import signal
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
URL_RE = re.compile(r"https://[a-z0-9][a-z0-9.-]*\.(?:lhr\.life|localhost\.run)")
SKIP_HOSTS = ("admin.localhost.run", "docs.localhost.run", "www.localhost.run", "localhost.run")
SSH_CMD = [
    "ssh", "-T",
    "-o", "StrictHostKeyChecking=accept-new",
    "-o", "ServerAliveInterval=30",
    "-o", "ExitOnForwardFailure=yes",
    "-R", "80:localhost:8080",
    "nokey@localhost.run",
]


def log(message: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} [tunnel] {message}", flush=True)


def update_env(url: str) -> None:
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    out: list[str] = []
    found = False
    for line in lines:
        if line.startswith("WEBAPP_URL="):
            out.append(f"WEBAPP_URL={url}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"WEBAPP_URL={url}")
    ENV_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")


def tunnel_url(line: str) -> str | None:
    for match in URL_RE.findall(line):
        url = match.rstrip("/")
        host = url.split("://", 1)[-1].lower()
        if any(host == skip or host.endswith("." + skip) for skip in SKIP_HOSTS):
            continue
        return url
    return None


def main() -> None:
    child: subprocess.Popen[str] | None = None

    def stop(*_args) -> None:
        if child and child.poll() is None:
            child.terminate()
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    while True:
        log("localhost.run ga ulanmoqda...")
        child = subprocess.Popen(
            SSH_CMD,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert child.stdout is not None
        for raw in child.stdout:
            clean = ANSI_RE.sub("", raw).replace("\r", "").strip()
            if not clean:
                continue
            low = clean.lower()
            if "tunneled with tls termination" in low:
                url = tunnel_url(clean)
                if url:
                    update_env(url)
                    log(f"WEBAPP_URL={url}")
                continue
            if " removed" in low or "permission denied" in low or "error" in low or "timed out" in low:
                log(clean[:200])
        child.wait()
        log("ulanish uzildi, 3 soniyadan so'ng qayta urinamiz...")
        time.sleep(3)


if __name__ == "__main__":
    main()
