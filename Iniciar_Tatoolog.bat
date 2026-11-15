@echo off
title Tatoolog — Sistema de Gestão para Estúdio de Tatuagem e Piercing
cd /d "%~dp0"

if exist "dist\StudioManager\StudioManager.exe" (
    start "" "dist\StudioManager\StudioManager.exe"
    exit
)

if exist "dist\Tatoolog\Tatoolog.exe" (
    start "" "dist\Tatoolog\Tatoolog.exe"
    exit
)

if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    start "" "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" main.py
    exit
)

python main.py

