@echo off
REM Run NovaLang (requires Python 3 installed as `python`)
if "%~1"=="" (
  python "%~dp0novalang.py"
) else (
  python "%~dp0novalang.py" %*
)
