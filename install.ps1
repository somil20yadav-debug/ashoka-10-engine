# Ashoka-10 Engine (A10) - one-line installer for Windows (PowerShell).
#
#   irm https://raw.githubusercontent.com/somil20yadav-debug/ashoka-10-engine/main/install.ps1 | iex
#
# What it does: clones the repo (or pulls if it is already here), creates a
# local .venv, installs A10 into it, and runs `a10 doctor`. Re-running the
# same command updates an existing install. Nothing is installed globally.
# Needs: Git and Python 3.10+ on PATH (tick "Add python.exe to PATH").
$ErrorActionPreference = "Stop"

$RepoUrl = if ($env:A10_REPO_URL) { $env:A10_REPO_URL } else { "https://github.com/somil20yadav-debug/ashoka-10-engine.git" }
$InstallDir = if ($env:A10_DIR) { $env:A10_DIR } else { "ashoka-10-engine" }

$Python = $null
foreach ($candidate in @("python", "py")) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) { $Python = $candidate; break }
}
if (-not $Python) {
    Write-Host "Python not found. Install Python 3.10+ from https://www.python.org/downloads/ (tick 'Add python.exe to PATH') and re-run."
    exit 1
}
& $Python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "A10 needs Python 3.10+. Please upgrade and re-run."
    exit 1
}
Write-Host "Using $(& $Python --version)"

if ((Test-Path "pyproject.toml") -and (Select-String -Path "pyproject.toml" -Pattern 'name = "ashoka-10-engine"' -Quiet)) {
    Write-Host "Already inside the A10 repo - installing in place."
} elseif (Test-Path (Join-Path $InstallDir ".git")) {
    Write-Host "Existing install found in .\$InstallDir - updating it."
    git -C $InstallDir pull --ff-only
    Set-Location $InstallDir
} else {
    git clone $RepoUrl $InstallDir
    Set-Location $InstallDir
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    & $Python -m venv .venv
}
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
& ".venv\Scripts\python.exe" -m pip install -e .

Write-Host ""
Write-Host "Running a10 doctor (health check)..."
& ".venv\Scripts\a10.exe" doctor
if ($LASTEXITCODE -ne 0) { Write-Host "Doctor reported something to fix - see above. The install itself finished." }

Write-Host ""
Write-Host "Done. Next steps:"
Write-Host "  cd $InstallDir"
Write-Host "  .venv\Scripts\a10.exe demo     # offline demo, no API key needed"
Write-Host "  .venv\Scripts\a10.exe wizard   # write a script, one question at a time"
Write-Host "Update later by re-running the same one-line install command."
