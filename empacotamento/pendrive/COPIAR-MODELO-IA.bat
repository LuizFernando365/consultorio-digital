@echo off
title Consultorio Digital - Modelo da IA
if not exist "%~dp0ollama-models" (echo Este pendrive nao tem o modelo da IA. & pause & exit /b 1)
echo Copiando o modelo da IA para %USERPROFILE%\.ollama\models
echo Leva alguns minutos. Nao tire o pendrive.
robocopy "%~dp0ollama-models" "%USERPROFILE%\.ollama\models" /E /NFL /NDL /NJH /NP
if %ERRORLEVEL% GEQ 8 (echo ERRO ao copiar o modelo. & pause & exit /b 1)
echo.
echo Pronto. Reinicie o Ollama e confira com: ollama list
pause
