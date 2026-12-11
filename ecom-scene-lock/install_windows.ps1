# Install the three ecommerce scene skills into the user-level Claude Code skills folder (Windows).
# Run from a clone of this repo:
#   powershell -ExecutionPolicy Bypass -File ecom-scene-lock\install_windows.ps1
# Copies product-lock-scene, product-cutout and real-photo-look side by side into
# %USERPROFILE%\.claude\skills\ (batch_inplace.py finds ..\..\real-photo-look from its own folder),
# then installs the Python packages. The API key is never written anywhere by this script.
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$dest = Join-Path $env:USERPROFILE ".claude\skills"
New-Item -ItemType Directory -Force -Path $dest | Out-Null

foreach ($s in "product-lock-scene", "product-cutout", "real-photo-look") {
    $src = Join-Path $repo ".claude\skills\$s"
    if (-not (Test-Path $src)) { throw "Missing $src - run this from a clone of the skills branch." }
    $target = Join-Path $dest $s
    if (Test-Path $target) { Remove-Item -Recurse -Force $target }   # replace an older copy of the same skill
    Copy-Item -Recurse -Path $src -Destination $target
    Get-ChildItem -Path $target -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
    Write-Host "installed $target"
}

$py = $null
foreach ($c in "python", "py") {
    if (Get-Command $c -ErrorAction SilentlyContinue) {
        & $c --version 2>$null
        if ($LASTEXITCODE -eq 0) { $py = $c; break }
    }
}
if (-not $py) { throw "Python not found. Install Python 3.10+ from python.org (tick 'Add to PATH'), then re-run." }
& $py -m pip install -r (Join-Path $dest "product-lock-scene\requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

$key = [Environment]::GetEnvironmentVariable("APIMART_API_KEY", "User")
if ($env:APIMART_API_KEY -or $key) {
    Write-Host "APIMART_API_KEY is set."
} else {
    Write-Host 'APIMART_API_KEY is not set. Run:  setx APIMART_API_KEY "<your key>"  then open a new terminal.'
}
Write-Host "Done. Restart Claude Code; the skills product-lock-scene, product-cutout and real-photo-look should be listed."
Write-Host "Interpreter for the skill commands on this machine: $py"
