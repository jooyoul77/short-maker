# ADB 풀테스트 2026-12-25
- 기기: SM-G975N (Galaxy S10+), Android 12, 1440x3040, 배터리 76% (충전 중)
- USB: **미연결** — `devices -l`에 USB 시리얼 없음(무선 항목만). USB 풀체크·usb_home.png 는 수행 못함(케이블/USB 디버깅 재확인 필요).
- Wi-Fi: wlan0 192.168.219.119, 이미 `192.168.219.119:5555` 로 연결됨. `-s` 지정으로 wm size·screencap(Test/mobile_agent/wifi_home.png, 1.37MB)·uiautomator dump 검증.
- tcpip 5555 재전환은 USB가 없어 불가(이미 무선 상태라 불필요).
- 결제·은행·메신저·삭제 동작 없음(읽기 전용).
