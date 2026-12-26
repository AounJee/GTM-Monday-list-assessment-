@echo off
cd /d "%~dp0web"
if not exist node_modules (
  echo Installing the review page, this takes a minute the first time...
  call npm install
)
echo.
echo Open http://localhost:3000 in your browser. Leave this window open while you use the page.
echo.
call npm run dev
pause
