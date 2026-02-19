@echo off
echo ============================================
echo  FAQ Assistant - Local AI Chatbot
echo ============================================
echo.

REM Check if Ollama is running
curl -s http://localhost:11434/api/version >nul 2>&1
if %errorlevel% neq 0 (
    echo [*] Starting Ollama...
    start "" "%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
    timeout /t 5 /nobreak >nul
) else (
    echo [OK] Ollama is already running
)

REM Verify models are available
echo [*] Checking Ollama models...
ollama list 2>nul | findstr "mistral" >nul
if %errorlevel% neq 0 (
    echo [*] Pulling mistral model (first run only, ~4.1 GB)...
    ollama pull mistral
)
ollama list 2>nul | findstr "nomic-embed-text" >nul
if %errorlevel% neq 0 (
    echo [*] Pulling nomic-embed-text model (first run only, ~274 MB)...
    ollama pull nomic-embed-text
)

echo.
echo [*] Starting FAQ Assistant on http://localhost:8501
echo     Press Ctrl+C to stop
echo.

REM Launch Streamlit — MCP servers and scheduler start automatically inside app.py
streamlit run frontend/app.py --server.port 8501 --server.headless false
