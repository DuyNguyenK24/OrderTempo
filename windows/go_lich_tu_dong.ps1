# Go lich tu dong da cai boi cai_lich_tu_dong.ps1
$TaskName = "NEO thu thap du lieu"
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
Write-Host "Da go lich '$TaskName'"
