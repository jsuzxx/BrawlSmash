@echo off
echo Compilando BrawlSmash...
python -m PyInstaller BrawlSmash.spec --clean
echo.
if exist dist\BrawlSmash.exe (
    echo LISTO: dist\BrawlSmash.exe
) else (
    echo ERROR: no se genero el ejecutable.
)
pause
