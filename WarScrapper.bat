@echo off
REM Double-click to start War Scrapper on Windows (opens http://127.0.0.1:8770).
cd /d "%~dp0"
where uv >nul 2>nul || (
  echo Installing uv...
  winget install --id=astral-sh.uv -e --accept-source-agreements --accept-package-agreements
  echo.
  echo uv installed. Close this window and double-click WarScrapper.bat again.
  pause
  exit /b
)
where ffmpeg >nul 2>nul || (
  echo Installing FFmpeg...
  winget install --id=Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
  echo.
  echo FFmpeg installed. Close this window and double-click WarScrapper.bat again.
  pause
  exit /b
)
uv sync -q
uv run python run.py %*
pause
