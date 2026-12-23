# 공폰 세팅 5단계 (서브 공폰 전용 — 메인 Z 폴드7 은 절대 연결 금지)

1. **개발자 옵션**: 설정 → 휴대전화 정보 → 소프트웨어 정보 → 빌드번호 7번 연타.
2. **USB 디버깅**: 개발자 옵션 → USB 디버깅 켜기 → USB 연결 후 "이 컴퓨터에서 항상 허용".
3. **화면 꺼짐 방지**: 개발자 옵션 → "충전 중 화면 켜짐 유지" 켜기(화면 시간 제한도 길게).
4. **배터리 최적화 해제**: 설정 → 앱 → 대상 앱 → 배터리 → 제한 없음(최적화 안 함).
5. **보안/로그인 확인**: 화면 잠금은 없음/간단히, 대상 앱 로그인은 주열님이 직접 1회. 2단계 인증·캡차는 도구가 건드리지 않음.

## 배포 루프
```
python Test/adb_point_helper/setup_platform_tools.py          # adb 설치 점검
python Test/adb_point_helper/adb_check.py                     # 공폰 시리얼 확인 → config.json
python Test/adb_point_helper/deploy_apk.py --apk 앱.apk --package com.example.app            # 드라이런
python Test/adb_point_helper/deploy_apk.py --apk 앱.apk --package com.example.app --install  # 실제 설치
```
결과 JSON 의 `logcat_errors`(최대 20줄)를 보고 수정 → 재빌드 → 재배포.
