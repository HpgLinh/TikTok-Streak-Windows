param([switch]$Check)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$title = 'TikTok Streak'
$regKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\TikTokStreak'
$taskName = 'TikTokStreak-Daily'
$root = [IO.Path]::GetFullPath((Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'TikTokStreak'))
$links = @(
    (Join-Path ([Environment]::GetFolderPath('Startup')) 'TikTok Streak.lnk'),
    (Join-Path ([Environment]::GetFolderPath('Programs')) 'TikTok Streak.lnk')
)
function Test-StreakTarget([string]$path) {
    $item = Get-Item -LiteralPath $path -Force
    if ($item.FullName -ne $root -and $item.DirectoryName -ne $root -and $item.Parent.FullName -ne $root) {
        throw "Đường dẫn ngoài thư mục ứng dụng: $path"
    }
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Không xóa liên kết: $path" }
    if ($item.PSIsContainer -and $item.FullName -ne $root) {
        $nestedLink = Get-ChildItem -LiteralPath $item.FullName -Force -Recurse -Attributes ReparsePoint | Select-Object -First 1
        if ($nestedLink) { throw "Phát hiện liên kết trong $path. Hãy kiểm tra thủ công." }
    }
}
try {
    if ((Resolve-Path -LiteralPath $PSScriptRoot).Path -ne $root) {
        throw 'Hãy dùng trình gỡ trong bản đã cài tại %LOCALAPPDATA%\TikTokStreak.'
    }
    Test-StreakTarget $root
    $appFiles = @('main.py','dom.py','contacts.py','history.py','test_streak.py','schedule.ps1','README.md',
        'requirements.txt','.gitignore','Quet-thu-TikTok.cmd','Sua-danh-sach-TikTok.cmd','Tray.cs',
        'TikTokStreak.exe','streak.ico','.use-chrome','.tray-status','.run.lock','.paused','.test-paused',
        'TikTokStreak-Daily.xml','install-tray.ps1','menu.py','TikTokStreak.cmd','friends.example.txt',
        '.public-install','LICENSE')
    $dataFiles = @('friends.txt','state.sqlite3','state.sqlite3-wal','state.sqlite3-shm','state.sqlite3-journal',
        'tiktok_streak.log','tiktok_streak.log.1','tiktok_streak.log.2','tiktok_streak.log.3','tiktok_streak.log.4')
    $service = New-Object -ComObject Schedule.Service
    $service.Connect()
    $folder = $service.GetFolder('\')
    $task = $folder.GetTasks(1) | Where-Object { $_.Name -eq $taskName } | Select-Object -First 1
    if ($task) {
        $actions = $task.Definition.Actions
        if ($actions.Count -ne 1 -or $actions.Item(1).Path -ne (Join-Path $root '.venv\Scripts\pythonw.exe') -or
            $actions.Item(1).Arguments -ne ('"'+(Join-Path $root 'main.py')+'" --send')) {
            throw 'Lịch cùng tên thuộc bản khác. Hãy kiểm tra Task Scheduler.'
        }
    }
    $shell = New-Object -ComObject WScript.Shell
    $ownedLinks = @($links | Where-Object {
        (Test-Path -LiteralPath $_ -PathType Leaf) -and $shell.CreateShortcut($_).TargetPath -eq (Join-Path $root 'TikTokStreak.exe')
    })
    if ((Test-Path -LiteralPath $regKey) -and (Get-ItemProperty -LiteralPath $regKey).InstallLocation -ne $root) {
        throw 'Mục gỡ ứng dụng thuộc một bản cài khác.'
    }
    $deleteData = $true
    if (-not $Check) {
        $question = "Gỡ TikTok Streak, lịch gửi và biểu tượng khay hệ thống?"+[Environment]::NewLine+[Environment]::NewLine+
            "Yes / Có — Gỡ và xóa cả phiên TikTok, danh sách, lịch sử và nhật ký của công cụ." +[Environment]::NewLine+
            "No / Không — Gỡ ứng dụng, giữ các dữ liệu trên trong thư mục cài đặt." +[Environment]::NewLine+
            "Cancel / Hủy — Không thay đổi gì." +[Environment]::NewLine+[Environment]::NewLine+
            "Chrome cá nhân, Python dùng chung, bản ZIP và các tệp đã tải bên ngoài ứng dụng sẽ được giữ lại."
        $answer = [Windows.Forms.MessageBox]::Show($question,$title,'YesNoCancel','Question','Button3')
        if ($answer -eq 'Cancel') { return }
        $deleteData = $answer -eq 'Yes'
    }
    $dirs = @('.venv','__pycache__')
    if ($deleteData) { $dirs += 'tiktok_profile'; $appFiles += $dataFiles }
    foreach ($leaf in $dirs + $appFiles) {
        $path = Join-Path $root $leaf
        if (Test-Path -LiteralPath $path) { Test-StreakTarget $path }
    }
    if ($Check) {
        [PSCustomObject]@{InstallLocation=$root; OwnedShortcuts=$ownedLinks.Count; TaskFound=[bool]$task;
            Registered=(Test-Path -LiteralPath $regKey); ProfileOption=$true; CheckedOnly=$true}
        return
    }
    Set-Location -LiteralPath $env:SystemRoot
    if ($task) { $task.Enabled = $false }
    [IO.File]::WriteAllText((Join-Path $root '.paused'),'Uninstall')
    $stop = $null
    if ([Threading.EventWaitHandle]::TryOpenExisting('Local\TikTokStreak.Tray.Close',[ref]$stop)) {
        [void]$stop.Set()
        $stop.Dispose()
    }
    $tray = Get-Process -Name TikTokStreak -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq (Join-Path $root 'TikTokStreak.exe') }
    if ($tray) { $tray | Wait-Process -Timeout 12 }
    $lock = Join-Path $root '.run.lock'
    $limit = (Get-Date).AddSeconds(45)
    while (Test-Path -LiteralPath $lock) {
        try {
            $handle = [IO.File]::Open($lock,'Open','ReadWrite','None')
            $handle.Dispose()
            break
        } catch [IO.IOException] {
            if ((Get-Date) -gt $limit) { throw 'Công cụ còn đang chạy. Hãy đóng phiên đăng nhập, sau đó gỡ lại.' }
            Start-Sleep -Milliseconds 500
        }
    }
    if ($task) { $folder.DeleteTask($taskName,0) }
    foreach ($link in $ownedLinks) { Remove-Item -LiteralPath $link -Force }
    foreach ($leaf in $dirs) {
        $path = Join-Path $root $leaf
        if (Test-Path -LiteralPath $path -PathType Container) {
            Test-StreakTarget $path
            if ((Resolve-Path -LiteralPath $path).Path -ne [IO.Path]::Combine($root,$leaf)) { throw 'Đường dẫn không khớp.' }
            Remove-Item -LiteralPath $path -Recurse -Force
        }
    }
    foreach ($leaf in $appFiles) {
        $path = Join-Path $root $leaf
        if (Test-Path -LiteralPath $path -PathType Leaf) { Remove-Item -LiteralPath $path -Force }
    }
    if (Test-Path -LiteralPath $regKey) { Remove-Item -LiteralPath $regKey -Force }
    Remove-Item -LiteralPath (Join-Path $root 'uninstall.ps1') -Force
    if (-not (Get-ChildItem -LiteralPath $root -Force | Select-Object -First 1)) {
        [IO.Directory]::Delete($root,$false)
    }
    $message = 'Đã gỡ TikTok Streak và lịch gửi.'
    if (Test-Path -LiteralPath $root) { $message += " Các tệp được giữ lại nằm ở $root" }
    [void][Windows.Forms.MessageBox]::Show($message,$title,'OK','Information')
} catch {
    if ($Check) { throw }
    [void][Windows.Forms.MessageBox]::Show(("Chưa gỡ xong. "+$_.Exception.Message),$title,'OK','Warning')
    exit 1
}
