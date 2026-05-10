param(
    [string]$BindHost = "0.0.0.0",
    [int]$Port = 1210,
    [string]$DbPath = "",
    [string]$CertFile = "",
    [string]$KeyFile = "",
    [string]$SessionSecret = "",
    [string]$RegistrationToken = "",
    [string]$PythonExecutable = "py.exe",
    [string[]]$PythonArguments = @("-3")
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

if ([string]::IsNullOrWhiteSpace($DbPath)) {
    $DbPath = Join-Path $RepoRoot "data\classmonitor.sqlite3"
}

if (-not [string]::IsNullOrWhiteSpace($SessionSecret)) {
    $env:CLASSMONITOR_SESSION_SECRET = $SessionSecret
}

if (-not [string]::IsNullOrWhiteSpace($RegistrationToken)) {
    $env:CLASSMONITOR_REGISTRATION_TOKEN = $RegistrationToken
}

if (-not [string]::IsNullOrWhiteSpace($CertFile)) {
    $env:CLASSMONITOR_CERT_FILE = $CertFile
}

if (-not [string]::IsNullOrWhiteSpace($KeyFile)) {
    $env:CLASSMONITOR_KEY_FILE = $KeyFile
}

$command = @(
    "-m", "backend.classmonitor.app",
    "--host", $BindHost,
    "--port", $Port,
    "--db", $DbPath
)

if (-not [string]::IsNullOrWhiteSpace($CertFile) -or -not [string]::IsNullOrWhiteSpace($KeyFile)) {
    if ([string]::IsNullOrWhiteSpace($CertFile) -or [string]::IsNullOrWhiteSpace($KeyFile)) {
        throw "CertFile and KeyFile must both be provided for HTTPS."
    }
    $command += @("--cert-file", $CertFile, "--key-file", $KeyFile)
}

Write-Host "Starting ClassMonitor backend from $RepoRoot"
Write-Host "Database: $DbPath"
Write-Host "Listening on $BindHost`:$Port"

& $PythonExecutable @PythonArguments @command
