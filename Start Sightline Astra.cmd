@echo off
setlocal
cd /d "%~dp0" || exit /b 1
echo Use your OpenAI project key only in the hidden prompt. Never put it in this file.
echo Check your API credit balance before approving analysis in Sightline.
call "Start Sightline.cmd" --astra
