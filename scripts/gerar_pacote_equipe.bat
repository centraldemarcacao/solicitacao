@echo off
rem Gera dist\Pacote_Equipe (depois de scripts\build.bat). Para publicar na rede:
rem   scripts\gerar_pacote_equipe.bat \\servidor\solicitacoes\atualizacao
cd /d "%~dp0\.."
if "%~1"=="" (
  python scripts\preparar_pacote.py
) else (
  python scripts\preparar_pacote.py --publicar "%~1"
)
pause
