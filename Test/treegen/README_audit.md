# ProcThreeTree 점검 (2026-12-23)
- 라이선스 MIT(LICENSE·GitHub API 확인). 저장소 전체 clone·npm install 안 함(약 300MB, node 빌드 스크립트 불필요).
- 점검 파일: plugins/blender/treegen.py(127.0.0.1:47831 통신만, exec/eval/subprocess 없음), 릴리스 TreeGen-Oak.zip(exe/dll/스크립트 없음: .treegen/.obj/.fbx/.ptt/json).
- 격리 사용: 애드온을 설치하지 않고 treegen.py 를 -b 모드에서 import 해 grow() 만 호출(scripts/scene.py).
- HDRI: Polyhaven CC0(kloofendal_48d_partly_cloudy_puresky, autumn_field_puresky 2K). PBR: D:\tools\3d-studio\assets_cc0 (oak_veneer_01, wood_floor 2K).
