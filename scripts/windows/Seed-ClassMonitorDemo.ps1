param(
    [string]$DbPath = "",
    [string]$AdminPassword = "adminpass",
    [string]$TeacherPassword = "teacherpass",
    [string]$PythonExecutable = "py.exe",
    [string[]]$PythonArguments = @("-3")
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

if ([string]::IsNullOrWhiteSpace($DbPath)) {
    $DbPath = Join-Path $RepoRoot "data\classmonitor.sqlite3"
}

$command = @(
    "scripts/seed_demo.py",
    "--db", $DbPath,
    "--admin-password", $AdminPassword,
    "--teacher-password", $TeacherPassword
)

& $PythonExecutable @PythonArguments @command
