@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Gera gerar_sintegra.exe e relatorio_excel.exe (nao precisam de Python instalado para rodar).
py --version >nul 2>&1 || (echo Instale o Python pelo python.org marcando "Add python.exe to PATH". & pause & exit /b 1)
py -m pip install --upgrade pyinstaller openpyxl
py -m PyInstaller --noconfirm --clean --onefile --console --name gerar_sintegra gerar_sintegra.py || goto erro
py -m PyInstaller --noconfirm --clean --onefile --console --name relatorio_excel --collect-submodules openpyxl relatorio_excel.py || goto erro
copy /y dist\gerar_sintegra.exe . >nul & copy /y dist\relatorio_excel.exe . >nul
echo PRONTO: gerar_sintegra.exe e relatorio_excel.exe estao nesta pasta.
pause & exit /b 0
:erro
echo Erro ao gerar. & pause & exit /b 1
