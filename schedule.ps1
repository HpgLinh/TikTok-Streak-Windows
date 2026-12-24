# Windows PowerShell 5.1 / PowerShell 7. No credentials stored.
[CmdletBinding(SupportsShouldProcess)]
param([switch]$Remove, [switch]$Export, [switch]$Disabled)

$ErrorActionPreference = 'Stop'
$taskName = 'TikTokStreak-Daily'
if ($Remove -and $Export) { throw 'Choose either -Export or -Remove.' }
if ($Remove) {
    if ($PSCmdlet.ShouldProcess($taskName, 'Unregister task')) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction Stop
        Write-Output 'Task removed. Local profile and history kept.'
    }
    return
}
$python = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$script = Join-Path $PSScriptRoot 'main.py'
foreach ($item in @($python, $script)) {
    if (-not (Test-Path -LiteralPath $item -PathType Leaf)) {
        throw "Missing $item. Follow the setup steps in README.md first."
    }
}
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$next = [DateTime]::Today.AddMinutes(5)
if ($next -le [DateTime]::Now) { $next = $next.AddDays(1) }
$start = $next.ToString("yyyy-MM-dd'T'HH:mm:ss", [Globalization.CultureInfo]::InvariantCulture)
$exe = [Security.SecurityElement]::Escape($python)
$target = [Security.SecurityElement]::Escape($script)
$folder = [Security.SecurityElement]::Escape($PSScriptRoot)
$enabled = if ($Disabled) { 'false' } else { 'true' }
$taskXml = @"
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Send Hi daily to verified TikTok conversations listed in friends.txt.</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>$start</StartBoundary>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
    <LogonTrigger><UserId>$sid</UserId><Delay>PT1M</Delay></LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Owner"><UserId>$sid</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <Enabled>$enabled</Enabled>
    <ExecutionTimeLimit>PT3H</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Owner"><Exec>
    <Command>$exe</Command><Arguments>"$target" --send</Arguments><WorkingDirectory>$folder</WorkingDirectory>
  </Exec></Actions>
</Task>
"@
$document = [xml]$taskXml
if ($Export) {
    $outFile = Join-Path $PSScriptRoot "$taskName.xml"
    if ($PSCmdlet.ShouldProcess($outFile, 'Save XML for manual import')) {
        $document.Save($outFile)
        Write-Output $outFile
    }
    return
}
if ($PSCmdlet.ShouldProcess($taskName, 'Register daily 00:05 and catch up one minute after logon')) {
    Register-ScheduledTask -TaskName $taskName -Xml $taskXml -ErrorAction Stop | Out-Null
    Get-ScheduledTaskInfo -TaskName $taskName -ErrorAction Stop | Select-Object TaskName, NextRunTime, LastTaskResult
}
