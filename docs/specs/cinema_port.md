# cinema_port — cinematic-city-blender 기법 3종 이식 (스펙)

출처: Prithvi-Web/cinematic-city-blender (MIT, 2026-12-28 README·LICENSE 확인). 코드 통째 복사 X, 아이디어만 재구현.
위치: `studio/blender_kit/cinema.py` (순수 numpy·표준 라이브러리, bpy 는 함수 안에서만 lazy import). 5.2.6 헤드리스 기준.

## 1. 부품별 미세 색 랜덤화 (Ch5/Ch6 `rnd`)
- `part_rnd(key:str)->float`: sha1(key) 기반 [0,1) 결정론(시계·random·hash() 금지).
- `jitter_rgb(rgb, rnd, amount=0.06)->tuple`: rnd=0.5 면 원색 그대로, rnd 0→1 로 명도 배율이 (1-amount)→(1+amount) 단조 증가, 0~1 클램프, 길이 3.
- `apply_part_jitter(objects, amount=0.06, seed="")`: bpy. 객체마다 `obj["rnd"]=part_rnd(seed+obj.name)` 저장, 재질 Base Color 에 Object Info(Random)→곱 노드로 연결(이미 있으면 중복 생성 금지).

## 2. 안개·빛줄기 후처리 (Ch9, 노이즈 0)
- `apply_haze(img, dist, dens=0.0009, color=(0.78,0.82,0.9), rays=None, cam_pos=None, lit_fn=None, shaft_gain=0.0, steps=24, sun_color=(1.0,0.92,0.75))->ndarray`
  - img (H,W,3) float 선형, dist (H,W) 미터(inf/nan 은 5000 으로 치환). T=exp(-dens*dist), out=img*T+color*(1-T).
  - lit_fn·rays·cam_pos·shaft_gain>0 이면 광선 따라 steps 번 샘플: P=cam_pos+rays*t, lit_fn(P)(H,W 0/1)을 누적해 `shaft_gain*dens*누적*sun_color` 를 더한다. 입력 배열은 수정 금지(복사본 반환), 결과 float32.
  - dens=0 이고 shaft 없음이면 입력과 동일.

## 3. 타일별 실제 픽셀 QA (Ch10)
- `tile_boxes(h,w,cols,rows)->dict[name->(x,y,w,h)]`: 이름 `r{행}_c{열}`, 빈틈·겹침 없이 전체를 덮는다.
- `check_tiles(img, cols=4, rows=3, black_mean=0.02, flat_std=0.004, clip_frac=0.5, hot_frac=0.001)->list[tuple[str,str]]`
  - img (H,W,3) float 0~1. 타일별: 평균<black_mean → (타일,"black"), std<flat_std → (타일,"flat"), 0.98 이상 픽셀 비율>clip_frac → (타일,"blown"), 4이웃 평균과 0.5 이상 차이나는 고립 픽셀 비율>hot_frac → (타일,"hot_pixels"). 정상이면 빈 리스트. black·blown 이면 flat 은 중복 보고하지 않는다(타일당 우선순위 black>blown>flat>hot_pixels 로 최대 1건씩, hot_pixels 는 별도 가능).
- `save_tiles(img_path, out_dir, cols=4, rows=3)->list[Path]`: PIL 로 타일 PNG 저장.
