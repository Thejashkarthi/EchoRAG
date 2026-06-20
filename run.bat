@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
title PlacementPulse - RAG Chatbot

echo.
echo  ==========================================
echo     PlacementPulse RAG Chatbot - Startup
echo           Team Antigravity
echo  ==========================================
echo.

:: -- Set environment variables
set PYTHONIOENCODING=utf-8
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
for /f "delims=" %%i in ('python -c "import certifi; print(certifi.where())"') do (
    set REQUESTS_CA_BUNDLE=%%i
    set SSL_CERT_FILE=%%i
    set CURL_CA_BUNDLE=%%i
)

:: -- Check .env has a real API key
findstr /C:"your_gemini_api_key_here" .env >nul 2>&1
if %errorlevel%==0 (
    echo  [WARNING] You have not set your Gemini API key yet!
    echo.
    echo  Open .env and replace:
    echo    GEMINI_API_KEY=your_gemini_api_key_here
    echo  with your real key from https://aistudio.google.com/apikey
    echo.
    pause
)

:: -- Step 1: Ingest data into ChromaDB (skip if already done)
if "%1"=="--force" goto :DO_INGEST
if exist "vectordb\chroma.sqlite3" (
    echo  [1/3] ChromaDB already populated -- skipping ingestion.
    echo        Use "run.bat --force" to re-ingest data.
) else (
    :DO_INGEST
    echo  [1/3] Ingesting interview experiences into ChromaDB...
    echo  -----------------------------------------------------
    python ingestion\chunk_embed.py
    if %errorlevel% neq 0 (
        echo.
        echo  [ERROR] Ingestion failed. See error above.
        pause
        exit /b 1
    )
)
echo.

:: -- Step 2: Start FastAPI backend in a new window
echo  [2/3] Starting FastAPI backend on http://localhost:8000 ...
start "PlacementPulse - FastAPI Backend" cmd /k ^
    "chcp 65001 >nul && set PYTHONIOENCODING=utf-8 && set REQUESTS_CA_BUNDLE=%REQUESTS_CA_BUNDLE% && set SSL_CERT_FILE=%SSL_CERT_FILE% && set HF_HUB_DISABLE_SYMLINKS_WARNING=1 && echo Backend starting... && uvicorn backend.main:app --reload --port 8000"

:: Wait for backend to be ready (polls every 5s, up to 60s)
echo  Waiting for backend to be ready (loading embedding model, this may take up to 60s)...
set BACKEND_READY=0
for /L %%i in (1,1,12) do (
    if !BACKEND_READY!==0 (
        timeout /t 5 /nobreak >nul
        python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=3)" >nul 2>&1
        if !errorlevel!==0 (
            set BACKEND_READY=1
            echo  [OK] Backend is ready at http://localhost:8000  ^(took %%i x 5s^)
        ) else (
            echo  [..] Still waiting... attempt %%i/12
        )
    )
)
if !BACKEND_READY!==0 (
    echo  [WARNING] Backend did not respond in 60s. Check the backend window for errors.
    echo  You can still try the frontend, but responses may fail until backend is ready.
)
echo.

:: -- Step 3: Start Streamlit frontend
echo  [3/3] Starting Streamlit frontend on http://localhost:8501 ...
echo  -----------------------------------------------------
echo  Press Ctrl+C to stop.
echo.
start "" http://localhost:8501
streamlit run frontend\app.py

echo.
echo  Goodbye!
pause
