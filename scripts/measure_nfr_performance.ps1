$ErrorActionPreference = "Stop"

$scriptPath = Join-Path $PSScriptRoot "measure_nfr_performance.py"
python $scriptPath
