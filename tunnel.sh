#!/usr/bin/env bash
# Vaqtinchalik HTTPS manzil (localhost.run) + WEBAPP_URL ni avtomatik yangilash.
# Server alohida jarayonda ishlab turishi kerak (./run.sh).
# Tunnel uzilsa skript qayta ulanadi va yangi manzilni .env ga yozadi;
# server 3 soniya ichida WEBAPP_URL va bot menyusidagi "Ilova" tugmasini yangilaydi.
# Doimiy ish uchun o'z domeningiz + Caddy/Nginx ishlatilsin (README, 5-bo'lim).
set -euo pipefail
cd "$(dirname "$0")"
exec .venv/bin/python tunnel_agent.py
