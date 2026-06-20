# run.ps1 — Start the full PlacementPulse stack
# Usage: .\run.ps1
# Run this from inside the placement-rag/ directory

$env:PYTHONIOENCODING = "utf-8"
$env:REQUESTS_CA_BUNDLE = (python -c "import certifi; print(certifi.where())")
$env:SSL_CERT_FILE = $env:REQUESTS_CA_BUNDLE
$env:CURL_CA_BUNDLE = $env:REQUESTS_CA_BUNDLE
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  PlacementPulse RAG Chatbot — Startup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Step 1: Ingest data
Write-Host "[1/3] Ingesting interview experiences into ChromaDB..." -ForegroundColor Yellow
python ingestion/chunk_embed.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Ingestion failed. Check the error above." -ForegroundColor Red
    exit 1
}
Write-Host ""

# Step 2: Start FastAPI backend in background
Write-Host "[2/3] Starting FastAPI backend on http://localhost:8000 ..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", `
    "cd '$PWD'; `$env:PYTHONIOENCODING='utf-8'; `$env:REQUESTS_CA_BUNDLE='$env:REQUESTS_CA_BUNDLE'; `$env:SSL_CERT_FILE='$env:SSL_CERT_FILE'; uvicorn backend.main:app --reload --port 8000" `
    -WindowStyle Normal

Start-Sleep -Seconds 3
Write-Host "Backend started — API docs at: http://localhost:8000/docs" -ForegroundColor Green
Write-Host ""

# Step 3: Start Streamlit frontend
Write-Host "[3/3] Starting Streamlit frontend on http://localhost:8501 ..." -ForegroundColor Yellow
Write-Host "Press Ctrl+C to stop the frontend." -ForegroundColor Gray
Write-Host ""
streamlit run frontend/app.py
