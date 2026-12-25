# adb USB + Wi-Fi 풀테스트 (2026-12-25) — 결과: 폰 미연결로 중단

- adb 경로: `C:\Users\ohjoo\AppData\Local\Microsoft\WinGet\Packages\Google.PlatformTools_Microsoft.Winget.Source_8wekyb3d8bbwe\platform-tools\adb.exe` (v1.0.41, 37.0.4) — PATH 에는 없음
- `adb devices -l` → 목록 비어 있음. `adb mdns services` → 없음. PC USB 장치에 안드로이드/ADB 항목 없음.
- 1단계(USB)·2단계(Wi-Fi)는 기기가 없어 실행하지 못했다. 스크린샷·ui_dump 도 만들지 않았다.

## 주열님이 할 일
1. 폰 USB 연결, 알림창에서 '파일 전송(MTP)' 선택.
2. 개발자 옵션 > USB 디버깅 ON, 폰 화면의 'USB 디버깅 허용' 팝업에서 허용(이 컴퓨터 항상 허용).
3. 연결되면 같은 지시를 다시 주세요. 그러면 USB → `tcpip 5555` → `connect IP:5555` 순서로 이어서 진행.
- Android 11+ 무선 디버깅 페어링: `adb pair <IP>:<페어링포트>` 후 6자리 코드 입력, 이어서 `adb connect <IP>:<연결포트>`.
