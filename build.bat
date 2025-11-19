@echo off
REM Script de compilação para File Watcher Uploader TVI
REM Cria um executável .exe standalone usando PyInstaller

echo ========================================
echo File Watcher Uploader TVI - Compilação
echo ========================================
echo.

REM Verificar se Python está instalado
python --version >nul 2>&1
if errorlevel 1 (
    echo ERRO: Python não está instalado ou não está no PATH
    echo Por favor instale Python 3.8 ou superior de python.org
    pause
    exit /b 1
)

echo [1/4] A instalar dependências...
pip install -r requirements.txt
if errorlevel 1 (
    echo ERRO: Falha ao instalar dependências
    pause
    exit /b 1
)

echo.
echo [2/4] A limpar ficheiros antigos de compilação...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist __pycache__ rmdir /s /q __pycache__
if exist watch_uploader.spec del watch_uploader.spec

echo.
echo [3/4] A compilar executável com PyInstaller...
echo Isto pode demorar alguns minutos...

REM Check if logo.png exists to use as icon
if exist logo.png (
    echo A usar logo TVI como ícone...
    pyinstaller --onefile --windowed --name "FileWatcherUploader_TVI" --icon=logo.png --add-data "logo.png;." watch_uploader.py
) else (
    echo Logo não encontrado, a compilar sem ícone...
    pyinstaller --onefile --windowed --name "FileWatcherUploader_TVI" watch_uploader.py
)

if errorlevel 1 (
    echo ERRO: Falha na compilação
    pause
    exit /b 1
)

echo.
echo [4/4] A limpar ficheiros temporários...
rmdir /s /q build
del watch_uploader.spec
if exist __pycache__ rmdir /s /q __pycache__

echo.
echo ========================================
echo COMPILAÇÃO BEM SUCEDIDA!
echo ========================================
echo.
echo O executável está localizado em:
echo %CD%\dist\FileWatcherUploader_TVI.exe
echo.
echo Pode agora:
echo 1. Executar o .exe directamente (sem instalação)
echo 2. Copiar para qualquer computador Windows
echo 3. Na primeira execução serão criados ficheiros de config em %%APPDATA%%\FileWatcherUploader
echo.
echo Desenvolvido para TVI
echo.
pause
