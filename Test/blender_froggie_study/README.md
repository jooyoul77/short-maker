# Froggie(Zha Art WFCBZE6vrGI) 스타일 0원 레시피 프로토타입
- 컷 분석: `refdb/youtube/WFCBZE6vrGI.json` (studio.ref_analyze). 영상은 튜토리얼 화면녹화 8컷(1부 에셋 → 리깅 → 2부 장면: 비·색보정). 구도=중앙 주인공, 중앙 웜/외곽 쿨, 비 오버레이.
- `froggie_recipe.py`: 잎(Plane+Subsurf+Wave+Layer Weight 림+Noise 질감 툰 Emission), 비(Noise 4D + Math Floor, 2프레임 스텝=12fps on twos), 상단 차광판+웜 스포트/쿨 필 라이트, 글레어 컴포지팅.
- `post_style.py`: 웜/쿨 그라데이션·블룸·필름 노이즈(컴포지터 보강).
- 한계: Open Painter 애드온은 헤드리스 미사용(Noise Texture 질감으로 대체). 개구리는 구체 대용.
- 실행: blender -b --python froggie_recipe.py -- D:/shorts_preview/blender_froggie_study → post_style.py → qa_gate run.
