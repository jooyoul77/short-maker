"""1단계 비교시트를 텔레그램으로 발송(기존 blender_critic_loop.telegram 재사용)."""
import sys
sys.path.insert(0, "D:/shorts-maker/scripts")
from blender_critic_loop import telegram

cap = ("[Froggie 1/8 blockout] 원작 최종 구도 vs 단순 박스 배치 비교\n"
       "1) 통나무·잎·꽃·가지·개구리 자리(청록 테두리)를 회색 박스로만 배치, 카메라는 원작 정면 구도\n"
       "2) 색·질감·비·조명·개구리 디테일은 일절 안 했음(2~8단계 대기)\n"
       "3) 구도 OK면 'OK', 고칠 곳 있으면 알려주세요 → 승인 전 2단계 진입 안 함")
print("sent:", telegram("D:/shorts_preview/blender_froggie_8step/01_blockout_compare.png", cap))
