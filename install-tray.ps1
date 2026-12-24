# Run as the Windows user who owns the local TikTokStreak installation.
$ErrorActionPreference = 'Stop'
$root = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'TikTokStreak'
if ((Resolve-Path -LiteralPath $PSScriptRoot).Path -ne $root -or
    ((Get-Item -LiteralPath $root).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'The tray app requires a dedicated installation at %LOCALAPPDATA%\TikTokStreak.'
}
foreach ($leaf in @('main.py','.venv\Scripts\pythonw.exe','Tray.cs','uninstall.ps1','friends.txt')) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $leaf) -PathType Leaf)) { throw "Missing $leaf" }
}
$exe = Join-Path $root 'TikTokStreak.exe'
$icon = Join-Path $root 'streak.ico'
$src = Join-Path $root 'Tray.cs'
$winps = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $compiler)) { $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
$shell = New-Object -ComObject WScript.Shell
$links = @(
    (Join-Path ([Environment]::GetFolderPath('Startup')) 'TikTok Streak.lnk'),
    (Join-Path ([Environment]::GetFolderPath('Programs')) 'TikTok Streak.lnk')
)
foreach ($path in $links) {
    if ((Test-Path -LiteralPath $path) -and $shell.CreateShortcut($path).TargetPath -ne $exe) {
        throw "Unrelated shortcut already exists: $path"
    }
}
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\TikTokStreak'
if ((Test-Path -LiteralPath $key) -and (Get-ItemProperty -LiteralPath $key).InstallLocation -ne $root) {
    throw 'A different application is already registered with this ID.'
}
$old = Get-Process -Name TikTokStreak -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }
if ($old) {
    $null = Start-Process -FilePath $exe -WindowStyle Hidden -ArgumentList '--quit' -Wait
    $old | Wait-Process -Timeout 15
}
& $compiler /nologo /codepage:65001 /optimize+ /target:winexe "/out:$exe" "$src"
if ($LASTEXITCODE -ne 0) { throw 'Cannot compile tray app.' }
$result = Start-Process -FilePath $exe -ArgumentList '--make-icon' -WindowStyle Hidden -PassThru -Wait
if ($result.ExitCode -ne 0) { throw 'Cannot create tray icon.' }
& $compiler /nologo /codepage:65001 /optimize+ /target:winexe "/win32icon:$icon" "/out:$exe" "$src"
if ($LASTEXITCODE -ne 0) { throw 'Cannot embed application icon.' }
foreach ($path in $links) {
    $shortcut = $shell.CreateShortcut($path)
    $shortcut.TargetPath = $exe
    $shortcut.WorkingDirectory = $root
    $shortcut.Description = 'TikTok Streak'
    $shortcut.IconLocation = "$exe,0"
    $shortcut.Save()
}
$values = @{
    DisplayName='TikTok Streak'
    DisplayVersion='1.0.0'
    DisplayIcon=('"'+$exe+'",0')
    InstallLocation=$root
    UninstallString=('"'+$winps+'" -NoProfile -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File "'+(Join-Path $root 'uninstall.ps1')+'"')
}
if (-not (Test-Path -LiteralPath $key)) { New-Item -Path $key -Force | Out-Null }
foreach ($field in $values.Keys) {
    New-ItemProperty -LiteralPath $key -Name $field -Value $values[$field] -PropertyType String -Force | Out-Null
}
foreach ($field in 'NoModify','NoRepair') {
    New-ItemProperty -LiteralPath $key -Name $field -Value 1 -PropertyType DWord -Force | Out-Null
}
$proc = Start-Process -FilePath $exe -WorkingDirectory $root -WindowStyle Hidden -PassThru
for ($i=0; $i -lt 45; $i++) {
    Start-Sleep -Milliseconds 400
    if ($proc.HasExited) { throw 'Tray exited unexpectedly.' }
    if ((Test-Path -LiteralPath "$root\.tray-status") -and
        (Get-Content -LiteralPath "$root\.tray-status" -Encoding UTF8 -First 1) -eq $proc.Id.ToString()) {
        Get-Content -LiteralPath "$root\.tray-status" -Encoding UTF8
        return
    }
}
throw 'The tray did not report its status in time.'
