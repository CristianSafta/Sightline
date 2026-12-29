param(
    [Parameter(Mandatory = $true)][string]$Blender,
    [Parameter(Mandatory = $true)][ValidateSet("check","render","variants")][string]$Stage
)
$ErrorActionPreference = "Stop"
if (Get-Process -Name blender -ErrorAction SilentlyContinue) { throw "Another Blender instance is active." }
$worker = Join-Path $PSScriptRoot "worker.py"
$log = Join-Path $env:TRANSFER_OUTPUT "scratch\$Stage.log"
$errors = Join-Path $env:TRANSFER_OUTPUT "scratch\$Stage.err"
$flags = @("-b", "--factory-startup", "--disable-autoexec", "-t", "2", "--python-exit-code", "1",
           "-P", ('"' + $worker + '"'), "--", $Stage)
$process = Start-Process -FilePath $Blender -WindowStyle Hidden -ArgumentList $flags -PassThru `
    -WorkingDirectory $env:TRANSFER_OUTPUT -RedirectStandardOutput $log -RedirectStandardError $errors
$process.PriorityClass = [System.Diagnostics.ProcessPriorityClass]::BelowNormal
$process.WaitForExit()
Get-Content -LiteralPath $errors
Get-Content -LiteralPath $log -Tail 8
if ($process.ExitCode -ne 0) { throw "Blender failed. See $log and $errors." }
