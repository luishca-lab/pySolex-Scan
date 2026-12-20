@echo off
REM pySolex-Scan stand-alone: runs the program with Python 3
python "%~dp0pySolex_Scan_standalone.py" %*
if errorlevel 1 pause
