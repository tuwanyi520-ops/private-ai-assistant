@echo off
chcp 65001 >nul
set PYTHONUTF8=1
title 涂涂的私人 AI 助理
rem 优先使用 .venv，不存在则回退到系统 Python
if exist ".\.venv\Scripts\python.exe" (
    call .\.venv\Scripts\python.exe -m uvicorn server:app --reload --port 8000
) else (
    echo [提示] 未找到 .venv，使用系统 Python 启动...
    python -m uvicorn server:app --reload --port 8000
)
pause