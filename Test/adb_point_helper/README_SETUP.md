# 공폰 adb 네이버페이 포인트 도우미 (초안)

대상: 집 PC에 USB로 연결한 **서브 공폰 전용**. 메인 `Z 폴드7` 은 절대 연결·사용 금지.

## USB 디버깅 3단계 (공폰에서)
1. 설정 → 휴대전화 정보 → 소프트웨어 정보 → **빌드번호 7번 연타** (개발자 옵션 켜짐)
2. 설정 → 개발자 옵션 → **USB 디버깅** 켜기
3. USB 로 PC 연결 → 폰 화면의 "USB 디버깅 허용" → **이 컴퓨터에서 항상 허용** → 확인

PC 에는 platform-tools(adb) 가 필요합니다(PATH 에 두거나 `ADB_PATH` 환경변수로 지정).

## 사용
```
python Test/adb_point_helper/adb_check.py            # 연결·기기 모델 확인
python Test/adb_point_helper/point_helper.py         # 드라이런(기본, 폰에 아무것도 안 함)
python Test/adb_point_helper/point_helper.py --run   # 실제 실행
```
- 처음 한 번 `adb_check.py` 로 공폰 시리얼을 확인하고, `config.json`(`config.example.json` 복사)의 `device_serial` 에 적습니다. 시리얼이 없고 기기가 여러 대면 `--run` 은 거부됩니다.
- 로그인은 **주열님이 공폰에서 직접 1회**. 이 도구는 로그인·2FA·캡차를 건드리지 않습니다.

## 안전 규칙 (코드에 강제됨)
- 기본 드라이런, `--run` 이어야 실제 동작.
- 메인 폰 모델(`blocked_models`, 기본 Z 폴드7 `SM-F966`)이면 즉시 거부.
- 동작 사이 `3~8초` 랜덤 대기(하한 3초 고정), 하루 상한(`daily_limit`, 기본 5) — `state.json` 에 기록.
- 화면에서 로그인·캡차·보안 문구가 보이면 **즉시 멈추고 텔레그램 알림**(`tools/telegram_notify.py` 의 기존 봇 설정 사용).
- 하는 일은 공식 링크 열기 → 화면 상태 확인뿐. 반복 클릭·자동 탭 없음. 링크는 `config.json` 의 `links` 에 주열님이 직접 넣은 공식 주소만 사용.
