# Rebuilds every artifact in order, then runs the tests. Run from the project root with .venv activated.
$ErrorActionPreference = "Stop"

function Step($label, $command) {
    Write-Host "`n== $label ==" -ForegroundColor Cyan
    Invoke-Expression $command
    if ($LASTEXITCODE -ne 0) { throw "$label failed (exit code $LASTEXITCODE)" }
}

Step "Generate synthetic MMM data"       "python -m mmm_rag.data.generate"
Step "Build readout deck and documents"  "python -m mmm_rag.docs.build"
Step "Build DuckDB and chunks"           "python -m mmm_rag.ingest.build"
Step "Build retrieval index"             "python -m mmm_rag.retrieval.build"
Step "Run tests"                         "pytest -q"

Write-Host "`nAll steps finished. Start the app with: streamlit run app.py" -ForegroundColor Green
