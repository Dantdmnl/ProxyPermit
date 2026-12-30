# Start the demo of the console on Windows. See scripts/dev/demo.py.
param(
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8080,
    [switch]$Reset
)

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
    if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
        Write-Host "Install Python 3.11 or later from https://www.python.org/downloads/ first."
        exit 1
    }
}

$DemoArguments = @((Join-Path $RepoRoot "scripts\dev\demo.py"), "--host", $HostAddress, "--port", $Port)
if ($Reset) { $DemoArguments += "--reset" }
& $Python @DemoArguments
exit $LASTEXITCODE
