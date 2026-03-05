@echo off
REM 知识星球爬虫批处理脚本
chcp 65001 >nul

REM 激活 Anaconda 环境并运行爬虫
call d:\anaconda3\Scripts\activate.bat

REM 检查参数是否为空
if "%1"=="" (
    echo Using default parameters...
    python zsxq_crawler.py --start-date 2025-01-01 --end-date 2026-01-19 --max-scroll 3000 --keyword 中泰股份
) else (
    echo Using custom parameters...
    python zsxq_crawler.py %*
)

pause
