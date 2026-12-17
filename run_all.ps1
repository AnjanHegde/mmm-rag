# Rebuilds every brand in order, then runs the tests. Run from the project root with .venv activated.
# Synthetic brands are regenerated from brand.yaml; a brand with real model outputs keeps its inputs as they are.
$ErrorActionPreference = "Stop"

function Step($label, $command) {
    Write-Host "`n== $label ==" -ForegroundColor Cyan
    Invoke-Expression $command
    if ($LASTEXITCODE -ne 0) { throw "$label failed (exit code $LASTEXITCODE)" }
}

$brands = @(python -m mmm_rag.brand)
$synthetic = @(python -m mmm_rag.brand --synthetic)

foreach ($b in $synthetic) {
    Step "$b - generate synthetic MMM data"       "python -m mmm_rag.data.generate --brand $b"
    Step "$b - build readout deck and documents"  "python -m mmm_rag.docs.build --brand $b"
}
Step "Check inputs, build databases and chunks"   "python -m mmm_rag.ingest.build"
foreach ($b in $brands) {
    Step "$b - build retrieval index"             "python -m mmm_rag.retrieval.build --brand $b"
}
Step "Run tests"                                  "pytest -q"

Write-Host "`nAll steps finished for: $($brands -join ', '). Start the app with: streamlit run app.py" -ForegroundColor Green
