# UFO² 스모크 (2026-12-25, Test 전용)
- 설치: src(shallow clone) 118MB + 최소 venv(py3.10, uiautomation/pywinauto/pywin32/pyautogui 등) 122MB ≈ 240MB. 전체 requirements(sentence-transformers·faiss 등)는 미설치.
- UIA(메모장): 67개 요소, 순회 0.06초(import 0.07초), 이름 51개·좌표 62개. 비전 모델 0, VRAM 0.
- Ollama: gemma4:12b 호출 OK(콜드로드 포함 8.5초), 이후 언로드 확인. UFO 설정은 agents.yaml API_TYPE "ollama" 지원.
- PiP: 문서상 "Windows RDP 루프백 중첩 데스크톱". 코드(CreateDesktop 등)에서는 구현 흔적 없음. RDP 호스트가 필요해 Windows 11 Home 에선 불가 → X(이 PC 기준).
- 스모크 스크립트: smoke_uia.py
