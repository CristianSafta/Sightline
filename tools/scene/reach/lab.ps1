param(
    [ValidateSet("check","preview")]
    [string]$Mode = "check",
    [ValidateSet("BelowNormal","Normal")]
    [string]$Priority = "BelowNormal"
)
$ErrorActionPreference = "Stop"
$blender = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$lab = Join-Path $root ".local\reach-render"
$worker = Join-Path $PSScriptRoot "worker.py"

$scratch = Join-Path $lab "scratch"
if (-not (Test-Path -LiteralPath $scratch)) { New-Item -ItemType Directory -Path $scratch | Out-Null }
$backup = @{}
try {
    foreach ($key in "TMP","TEMP","BLENDER_USER_RESOURCES","PYTHONPYCACHEPREFIX","XDG_CACHE_HOME") {
        $backup[$key] = [Environment]::GetEnvironmentVariable($key)
        [Environment]::SetEnvironmentVariable($key,$scratch)
    }
    foreach ($key in "OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS") {
        $backup[$key] = [Environment]::GetEnvironmentVariable($key)
        [Environment]::SetEnvironmentVariable($key,"2")
    }
    $outLog = Join-Path $scratch "$Mode.log"
    $errorLog = Join-Path $scratch "$Mode.err"
    $opts = @("-b","--factory-startup","--disable-autoexec","-t","2","--python-exit-code","1","-P",('"' + $worker + '"'),"--",$Mode)
    $process = Start-Process -WindowStyle Hidden -FilePath $blender -WorkingDirectory $lab -ArgumentList $opts -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errorLog
    $process.PriorityClass = $Priority
    $process.WaitForExit()
    Get-Content -LiteralPath $errorLog
    Get-Content -LiteralPath $outLog -Tail 32
    if ($process.ExitCode -ne 0) { throw "Blender failed, see $outLog" }
    if ($Mode -eq "preview") {
        $assets = Join-Path (Split-Path -Parent $lab) "art"
        $plate = Join-Path $assets "plate.png"
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $plate).Hash -ne "bad6d905d188bed29fced692afbb085ac60923aa68e0bf2e46c49250f7c02dba") { throw "Shelf plate checksum mismatch" }
        $ffmpeg = Join-Path $assets ".venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe"
        $poses = @("upper_rest","upper_upper","upper_lower","lower_rest","lower_upper","lower_lower")
        foreach ($pose in $poses) {
            $ops = @("-v","error","-nostdin","-y","-threads","2","-i","..\art\plate.png","-threads","2","-i","scratch\$pose.png","-filter_complex_threads","2","-filter_complex","[0:v][1:v]overlay=0:0:format=rgb:alpha=straight","-frames:v","1","-threads","2","$pose.png")
            $composite = Start-Process -FilePath $ffmpeg -WorkingDirectory $lab -WindowStyle Hidden -ArgumentList $ops -PassThru -RedirectStandardError (Join-Path $scratch "$pose.err")
            $composite.PriorityClass = [System.Diagnostics.ProcessPriorityClass]::BelowNormal
            $composite.WaitForExit()
            if ($composite.ExitCode -ne 0) { throw "Overlay failed on $pose" }
            Get-Item -LiteralPath (Join-Path $lab "$pose.png") | Select-Object FullName,Length
        }
    }
} finally {
    foreach ($key in $backup.Keys) { [Environment]::SetEnvironmentVariable($key,$backup[$key]) }
}
