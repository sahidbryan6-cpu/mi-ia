@echo off
chcp 65001 >nul
title Mi IA - llave (celular)
cd /d "%~dp0"
rem Servidor de la llave: solo en 127.0.0.1. Mi IA ya usa el 8765, por eso la llave va en el 8766.
rem Para el celular: tailscale serve --bg 8766   (NUNCA "tailscale funnel")
python -m modo_pro.llave.servidor --puerto 8766
pause
