# Tailscale + TailRemote + scrcpy 사전 점검 (2026-12-26)

| 항목 | 상태 |
|---|---|
| Tailscale 1.98.4 | 설치됨, **Logged out** (로그인 필요, 새 버전 1.106.6 있음) |
| scrcpy 5.1 | 이번에 winget 으로 설치 완료 (`Genymobile.scrcpy`) |
| adb → 192.168.219.119:5555 (S10+) | 연결 확인 `device` 상태 |
| TailRemote v2.4.0 (2026-12-21) | 미설치, 다운로드도 아직 안 함 (준비만) |

## TailRemote 설치 파일 (LewisOrton/tailremote Releases)
- `TailRemote-2.4.0-windows-x64-setup.exe` SHA-256 `e62eebdcd6314278667229d4e99cbd71392ff0af0b0996fd119c39541d6c85b9`
- `TailRemote-2.4.0-windows-x64.zip` SHA-256 `867fedf89a83e7e9f906d4d49406c1862885c2a6c01bf905266729f38850b4b7`
- 설치 전 `Get-FileHash` 로 위 값과 대조. 새 빈 폴더에 받고 거기서 실행하지 않는다.
- 라이선스 AGPL-3.0, 포트포워딩 금지.

## 주열님이 할 일 (Tailscale 무료 플랜, 3줄)
1. PC 트레이 Tailscale → 로그인 (구글 등 계정). 폰(Z폴드7)에도 같은 계정으로 Tailscale 앱 로그인.
2. 관리 콘솔 https://login.tailscale.com/admin/dns → MagicDNS 켜기 → HTTPS Certificates 켜기.
3. PC 에서 `tailscale serve --bg <TailRemote 포트>` 로 tailnet 안에서만 HTTPS 노출 (Funnel 은 켜지 않는다).

## 다음 단계 (로그인 후)
- TailRemote 설치(해시 검증) → serve → 폰 크롬에서 `https://<PC>.<tailnet>.ts.net` 접속.
- 시험: `scrcpy -s 192.168.219.119:5555` (아직 창 띄우기 드라이런은 안 함, 버전·adb 연결만 확인).
- 새 셸에서 PATH 반영 필요(방금 설치). Prod 워커(PID 35576) 는 건드리지 않음.
