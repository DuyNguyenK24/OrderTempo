# Cai lich tu dong: thu Hai - thu Sau, 08:45 tu chay bo ghi du lieu (thu_thap.py).
# Chay 1 lan trong PowerShell, tai thu muc du an:
#     powershell -ExecutionPolicy Bypass -File .\windows\cai_lich_tu_dong.ps1
# Go lich:
#     powershell -ExecutionPolicy Bypass -File .\windows\go_lich_tu_dong.ps1
#
# Luu y: may phai BAT va dang DANG NHAP Windows luc 08:45. Lich nay co the danh thuc may dang ngu
# (Sleep) nhung KHONG bat duoc may da tat han.

$ErrorActionPreference = "Stop"
$TaskName = "NEO thu thap du lieu"
$Dir = Split-Path -Parent $PSScriptRoot   # thu muc du an (cha cua windows\)

$Py = (Get-Command py -ErrorAction SilentlyContinue).Source
$PyArgs = "thu_thap.py"
if (-not $Py) {
    $Py = (Get-Command python -ErrorAction SilentlyContinue).Source
}
if (-not $Py) { throw "Khong tim thay Python (py hoac python)." }

$Action = New-ScheduledTaskAction -Execute $Py -Argument $PyArgs -WorkingDirectory $Dir
$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 8:45am
$Settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 7) -MultipleInstances IgnoreNew
$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal -Force | Out-Null

Write-Host "Da cai lich '$TaskName': thu Hai-thu Sau 08:45, chay $Py $PyArgs trong $Dir"
Write-Host "Kiem tra: mo Task Scheduler (taskschd.msc) -> Task Scheduler Library -> '$TaskName'"
