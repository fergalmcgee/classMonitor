param(
    [string]$TaskName = "ClassMonitorBackend",
    [string]$PythonExecutable = "py.exe",
    [string[]]$PythonArguments = @("-3"),
    [string]$BindHost = "0.0.0.0",
    [int]$Port = 1210,
    [string]$DbPath = "",
    [string]$CertFile = "",
    [string]$KeyFile = "",
    [string]$SessionSecret = "",
    [string]$RegistrationToken = ""
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path

if ([string]::IsNullOrWhiteSpace($DbPath)) {
    $DbPath = Join-Path $RepoRoot "data\classmonitor.sqlite3"
}

$startupScript = Join-Path $RepoRoot "scripts\windows\Start-ClassMonitorBackend.ps1"

$taskArgument = @(
    "-NoProfile",
    "-ExecutionPolicy", "Bypass",
    "-File", ('"{0}"' -f $startupScript),
    "-BindHost", $BindHost,
    "-Port", $Port,
    "-DbPath", ('"{0}"' -f $DbPath)
)

if (-not [string]::IsNullOrWhiteSpace($CertFile)) {
    $taskArgument += @("-CertFile", ('"{0}"' -f $CertFile))
}
if (-not [string]::IsNullOrWhiteSpace($KeyFile)) {
    $taskArgument += @("-KeyFile", ('"{0}"' -f $KeyFile))
}
if (-not [string]::IsNullOrWhiteSpace($SessionSecret)) {
    $taskArgument += @("-SessionSecret", ('"{0}"' -f $SessionSecret))
}
if (-not [string]::IsNullOrWhiteSpace($RegistrationToken)) {
    $taskArgument += @("-RegistrationToken", ('"{0}"' -f $RegistrationToken))
}
if ($PythonExecutable) {
    $taskArgument += @("-PythonExecutable", ('"{0}"' -f $PythonExecutable))
}
foreach ($pythonArgument in $PythonArguments) {
    $taskArgument += @("-PythonArguments", ('"{0}"' -f $pythonArgument))
}

$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument ($taskArgument -join " ")
$trigger = New-ScheduledTaskTrigger -AtStartup
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Force | Out-Null

Write-Host "Scheduled task registered: $TaskName"
