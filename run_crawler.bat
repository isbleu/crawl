@echo off
REM 知识星球爬虫批处理脚本
chcp 65001 >nul

REM 激活 Anaconda 环境并运行爬虫
call d:\anaconda3\Scripts\activate.bat

REM 获取昨天的日期
for /f "delims=" %%a in ('powershell -command "(Get-Date).AddDays(-1).ToString('yyyy-MM-dd')"') do set YESTERDAY=%%a

REM 获取今天的日期
for /f "delims=" %%a in ('powershell -command "(Get-Date).ToString('yyyy-MM-dd')"') do set TODAY=%%a

REM 检查参数是否为空
if "%1"=="" (
    echo Using default parameters...
    echo Start Date: %YESTERDAY%
    echo End Date: %TODAY%
    python zsxq_crawler.py --start-date %YESTERDAY% --end-date %TODAY% --max-scroll 1000
) else (
    echo Using custom parameters...
    python zsxq_crawler.py %*
)

pause
