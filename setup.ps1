# Per-user installation. No scheduled sending until the user opts in.
[CmdletBinding()]
param([switch]$Check)
$ErrorActionPreference = 'Stop'
$root = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'TikTokStreak'
$marker = Join-Path $root '.public-install'
$files = @('main.py','history.py','contacts.py','dom.py','menu.py','Tray.cs','schedule.ps1',
    'install-tray.ps1','uninstall.ps1','friends.example.txt','requirements.txt','README.md','LICENSE','TikTokStreak.cmd')
foreach ($leaf in $files) {
    if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $leaf) -PathType Leaf)) { throw "Missing file: $leaf" }
}
$python = $null
foreach ($opt in '-3.13','-3.12','-3.11','python') {
    $program = if ($opt -eq 'python') { 'python.exe' } else { 'py.exe' }
    if (-not (Get-Command $program -ErrorAction SilentlyContinue)) { continue }
    $options = @()
    if ($opt -ne 'python') { $options += $opt }
    $probe = 'import sys; print(sys.executable) if (3,11)<=sys.version_info[:2]<=(3,13) and sys.maxsize>2**32 else sys.exit(1)'
    try {
        $candidate = & $program @options -c $probe 2>$null
        if ($LASTEXITCODE -eq 0 -and $candidate -and (Test-Path -LiteralPath $candidate)) {
            $python = $candidate
            break
        }
    } catch { continue }
}
if (-not $python) { throw 'Install 64-bit Python 3.11, 3.12 or 3.13 from python.org with the py launcher.' }
$service = New-Object -ComObject Schedule.Service
$service.Connect()
$existing = $service.GetFolder('\').GetTasks(1) | Where-Object { $_.Name -eq 'TikTokStreak-Daily' }
$pf86 = [Environment]::GetFolderPath('ProgramFilesX86')
$browser = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "$pf86\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path -LiteralPath $_ }
if ($Check) {
    [PSCustomObject]@{Python=$python; Chrome=[bool]$browser; Target=$root; ExistingSchedule=[bool]$existing; CheckedOnly=$true}
    return
}
if (Test-Path -LiteralPath $root) {
    if ((Get-Item -LiteralPath $root -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing to install into a link.' }
    if (-not (Test-Path -LiteralPath $marker)) {
        $other = Get-ChildItem -LiteralPath $root -Force | Where-Object { $_.Name -notmatch '^(friends\.txt|tiktok_profile|state\.sqlite3(-wal|-shm|-journal)?|tiktok_streak\.log(\.[1-4])?)$' }
        if ($other) { throw "Existing files found in $root. Setup will not overwrite this installation." }
    }
}
if ($existing) {
    if ((Test-Path -LiteralPath $marker) -and (Test-Path -LiteralPath "$root\menu.py")) {
        if (-not (Test-Path -LiteralPath "$root\TikTokStreak.exe") -or -not (Test-Path -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\TikTokStreak')) {
            & "$root\install-tray.ps1"
        }
        Write-Output 'Installation already exists. Opening the menu.'
        return
    }
    throw 'An existing TikTokStreak-Daily task was found. No changes made.'
}
New-Item -ItemType Directory -Force -Path $root | Out-Null
[IO.File]::WriteAllText($marker,'1.0.0')
foreach ($leaf in $files) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot $leaf) -Destination $root -Force }
if (-not (Test-Path -LiteralPath "$root\friends.txt")) {
    Copy-Item -LiteralPath "$root\friends.example.txt" -Destination "$root\friends.txt"
}
[IO.File]::WriteAllText((Join-Path $root '.paused'),'Disabled on first install')
Write-Output 'Creating the local Python environment...'
& $python -m venv (Join-Path $root '.venv')
if ($LASTEXITCODE) { throw 'Cannot create the Python environment.' }
$venv = Join-Path $root '.venv\Scripts\python.exe'
& $venv -m pip install --disable-pip-version-check -r "$root\requirements.txt"
if ($LASTEXITCODE) { throw 'Cannot install Playwright. Check network access and run Setup.cmd again.' }
if ($browser) {
    [IO.File]::WriteAllText((Join-Path $root '.use-chrome'),'Separate Chrome profile')
} else {
    & $venv -m playwright install chromium
    if ($LASTEXITCODE) { throw 'Cannot install Chromium. Check network access and try again.' }
}
& "$root\schedule.ps1" -Disabled
& "$root\install-tray.ps1"
Write-Output 'Setup complete. Automatic sending is OFF.'
