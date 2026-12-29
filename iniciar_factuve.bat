@echo off
title FactuVE - Servidor Local (SQLite + PWA)
echo ========================================================
echo   Iniciando FactuVE (Backend FastAPI + Frontend PWA)
echo ========================================================

start "FactuVE Backend API (8000)" cmd /k "cd /d "%~dp0backend" && python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
timeout /t 2 /nobreak >nul
start "FactuVE Frontend PWA (5173)" cmd /k "cd /d "%~dp0" && npm.cmd run dev -- --host"
timeout /t 2 /nobreak >nul
start http://localhost:5173

echo Listo! Se abrio http://localhost:5173 en tu navegador.
