# 1초 롤백: 서비스 제거 (관리자 PowerShell). 기존 작업 'control-tower-mvp' 는 collector 롤백이 담당하므로 건드리지 않는다.
$svc = 'ShortsStreamlit'
sc.exe stop $svc | Out-Null
sc.exe delete $svc
sc.exe query $svc
