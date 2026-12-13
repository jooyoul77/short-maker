# 작업 스케줄러 "blog-auto" 해제
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
try {
  Unregister-ScheduledTask -TaskName 'blog-auto' -Confirm:$false -ErrorAction Stop
  "[{0}] unregistered: blog-auto" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') | Out-File -Append -Encoding utf8 (Join-Path $root 'install_blog_auto_task.log')
} catch { Write-Host ("not registered or failed: {0}" -f $_.Exception.Message) }
