@echo off
title Liberar Rede Mobile - Studio Manager
chcp 65001 >nul
echo =====================================================================
echo  LIBERANDO PORTA 8090 NO FIREWALL DO WINDOWS PARA REDE LOCAL / WI-FI
echo =====================================================================
echo.

:: Executa comandos netsh para deletar regra antiga e adicionar nova regra liberando a porta 8090 para todos os perfis
netsh advfirewall firewall delete rule name="StudioManager Sync 8090" >nul 2>&1
netsh advfirewall firewall add rule name="StudioManager Sync 8090" dir=in action=allow protocol=TCP localport=8090 profile=any

if %errorlevel% equ 0 (
    echo [SUCESSO] Porta 8090 liberada com sucesso para todos os perfis (Cabo, Wi-Fi e Dominio)!
    echo Os celulares Android ja podem se conectar ao Studio Manager na rede local.
) else (
    echo [AVISO] Nao foi possivel alterar as regras do Firewall diretamente.
    echo Por favor, clique com o botao direito neste arquivo e selecione:
    echo "Executar como Administrador"
)

echo.
echo =====================================================================
pause

