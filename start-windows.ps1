$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

if ($args.Count -eq 0) {
    try {
        $studioActive = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/bootstrap' -TimeoutSec 2
        if ($studioActive.profiles.mystery -and $studioActive.profiles.coding -and $studioActive.profiles.adhd) {
            Start-Process 'http://127.0.0.1:8765/'
            return
        }
    } catch {
        # A local instance has not started yet.
    }
}

$studioBundle = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies'
$studioBundledPython = Join-Path $studioBundle 'python\python.exe'
$studioPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$studioDependencyCheck = "import importlib.util,sys; sys.exit(not all(importlib.util.find_spec(name) for name in ('reportlab', 'pypdf', 'PIL', 'pymupdf')))"

if (-not (Test-Path -LiteralPath $studioPython)) {
    $studioBundleReady = $false
    if (Test-Path -LiteralPath $studioBundledPython) {
        & $studioBundledPython -c $studioDependencyCheck
        $studioBundleReady = $LASTEXITCODE -eq 0
    }
    if ($studioBundleReady) {
        $studioPython = $studioBundledPython
        $env:PATH = (Join-Path $studioBundle 'native\poppler\Library\bin') + ';' + $env:PATH
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3 -m venv .venv
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        & python -m venv .venv
    } else {
        throw 'Zainstaluj Python 3.11 lub nowszy i uruchom skrypt ponownie.'
    }
}

if ($studioPython -ne $studioBundledPython) {
    & $studioPython -c $studioDependencyCheck
    if ($LASTEXITCODE -ne 0) {
        & $studioPython -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw 'Nie udalo sie zainstalowac bibliotek aplikacji.' }
    }
}

& $studioPython -m kdp_studio.server @args
