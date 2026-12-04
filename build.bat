@echo off
setlocal
echo Compilando BrawlSmash...

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python no esta instalado o no esta en PATH.
    goto :error
)

python -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    echo Instalando PyInstaller...
    python -m pip install --upgrade pyinstaller
    if errorlevel 1 goto :error
)

python -m PyInstaller BrawlSmash.spec --clean --noconfirm
if errorlevel 1 goto :error

if exist dist\BrawlSmash.exe (
    echo.
    echo LISTO: dist\BrawlSmash.exe
    goto :end
)

echo ERROR: no se genero el ejecutable.
goto :error

:error
echo.
echo La compilacion fallo. Revisa los mensajes anteriores.
pause
exit /b 1

:end
pause
