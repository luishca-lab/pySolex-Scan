@echo off
REM Builds pySolex-Scan.exe (Windows) with PyInstaller
python -m pip install --upgrade pyinstaller pywin32
python -m PyInstaller --onefile --windowed --name pySolex-Scan --icon "%~dp0pySolex_Scan.ico" --add-data "%~dp0pySolex_Scan.ico;." "%~dp0pySolex_Scan_standalone.py"
echo.
echo The program is in the "dist" folder: dist\pySolex-Scan.exe
pause
