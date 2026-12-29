param([Parameter(Mandatory)][string]$MeshPath)
$ErrorActionPreference = 'Stop'
$destination = Join-Path ([IO.Path]::GetTempPath()) ("ssui-bvhmesh-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $destination | Out-Null
Copy-Item -LiteralPath $MeshPath -Destination (Join-Path $destination 'mesh.glb')
Copy-Item -Path "$PSScriptRoot/*.nut" -Destination $destination
$log = Join-Path $destination 'engine.log'
$png = Join-Path $destination 'chair.png'
$proc = Start-Process -FilePath (Get-Command eve).Source -ArgumentList 'run' -WorkingDirectory $destination -WindowStyle Hidden -PassThru -RedirectStandardOutput $log -RedirectStandardError (Join-Path $destination 'stderr.log')
try {
    $deadline = (Get-Date).AddSeconds(20)
    while (!$proc.HasExited -and (Get-Date) -lt $deadline) {
        if ((Test-Path -LiteralPath $png) -and (Get-Item -LiteralPath $png).Length -gt 1024) { break }
        Start-Sleep -Milliseconds 100
    }
    if (!(Test-Path -LiteralPath $png) -or (Get-Item -LiteralPath $png).Length -le 1024) {
        throw "Missing or empty render. Check $log"
    }
} finally {
    if (!$proc.HasExited) {
        $null = $proc.CloseMainWindow()
        if (!$proc.WaitForExit(1500)) { Stop-Process -InputObject $proc }
    }
}
Get-Content -LiteralPath $log | Select-String 'meshes=|extent |capture=|error'
Write-Output $png
