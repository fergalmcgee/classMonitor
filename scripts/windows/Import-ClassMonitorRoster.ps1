param(
    [string]$DbPath = "",
    [string]$TeachersCsv = "",
    [string]$StudentsCsv = "",
    [string]$MembershipsCsv = "",
    [string]$ClassesCsv = "",
    [string]$DevicesCsv = "",
    [string]$DefaultTeacherPassword = "changeme",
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
    "scripts/import_roster.py",
    "--db", $DbPath,
    "--default-teacher-password", $DefaultTeacherPassword
)

if (-not [string]::IsNullOrWhiteSpace($TeachersCsv)) {
    $command += @("--teachers", $TeachersCsv)
}
if (-not [string]::IsNullOrWhiteSpace($StudentsCsv)) {
    $command += @("--students", $StudentsCsv)
}
if (-not [string]::IsNullOrWhiteSpace($MembershipsCsv)) {
    $command += @("--memberships", $MembershipsCsv)
}
if (-not [string]::IsNullOrWhiteSpace($ClassesCsv)) {
    $command += @("--classes", $ClassesCsv)
}
if (-not [string]::IsNullOrWhiteSpace($DevicesCsv)) {
    $command += @("--devices", $DevicesCsv)
}

& $PythonExecutable @PythonArguments @command
