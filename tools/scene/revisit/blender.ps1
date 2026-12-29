param([Parameter(Mandatory = $true)][string]$Blender, [switch]$Check)
$ErrorActionPreference = "Stop"
$worker = Join-Path $PSScriptRoot "worker.py"
$flags = @("-b", "--factory-startup", "--disable-autoexec", "-t", "2", "--python-exit-code", "1",
           "-P", ('"' + $worker + '"'), "--")
if ($Check) { $flags += "--check" }
$process = Start-Process -FilePath $Blender -ArgumentList $flags -WindowStyle Hidden -PassThru `
    -WorkingDirectory $env:REVISIT_STAGE -RedirectStandardOutput "blender.log" -RedirectStandardError "blender.err"
$process.PriorityClass = [System.Diagnostics.ProcessPriorityClass]::BelowNormal
$process.WaitForExit()
Get-Content -LiteralPath "blender.log" -Tail 12
Get-Content -LiteralPath "blender.err"
exit $process.ExitCode
