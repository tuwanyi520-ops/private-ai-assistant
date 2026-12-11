@echo off
chcp 65001 >nul
title 涂涂的私人 AI 助理
echo 正在启动私人助理，请稍候...
call .\.venv\Scripts\python.exe nice_ui_agent.py
pause