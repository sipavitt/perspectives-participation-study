@echo off
python "%~dp0deployment\publish.py"
exit /b %errorlevel%
