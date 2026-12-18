# 여의도 OSM 건물 footprint·도로 캐시 — 출처·라이선스

- `yeouido_buildings.json` — 여의도(서울 영등포구) 일대 실측 건물 footprint 캐시.
- `yeouido_roads.json` — 같은 OSM 추출에서 뽑은 여의도 도로 중심선 351개 way 캐시 (`scripts/three3d_osm_yeouido_roads.py`, highway/lanes/oneway/width_m/coords, center_shift_m `[189.9566, 55.7066]`). `s1.street_detail`·`s4.traffic_stream` 이 사용.

- 데이터 출처: **© OpenStreetMap contributors**
- 라이선스: **ODbL 1.0** (Open Database License) — https://opendatacommons.org/licenses/odbl/1-0/
- 라이선스 안내: https://www.openstreetmap.org/copyright
- 받은 곳: OpenStreetMap main API 0.6 `/map` 추출
  - `https://api.openstreetmap.org/api/0.6/map?bbox=126.9100,37.5180,126.9480,37.5370`
  - 2026-12-18 1회 내려받아 캐시(이후 Blender 실행은 네트워크를 호출하지 않음).
  - 같은 시각 공개 Overpass 미러 6곳이 모두 오류(406/403/504/내부 DB 오류)여서, 동일한 실데이터를 주는 OSM 0.6 `/map` 엔드포인트를 사용했다.
- 정규화: `scripts/three3d_osm_yeouido_fetch.py` (way/relation `building` 태그, `height`/`building:levels`, `out geom` 상당의 노드 좌표).
- 수록: 건물 617동(way 607 + multipolygon relation 10), `height` 520 · `building:levels` 534 · `name` 263, bbox `(37.5180,126.9100)-(37.5370,126.9480)`, 원점 `37.527, 126.927`.
- 표기 의무(ODbL): 영상·이미지에 `Map data from OpenStreetMap contributors · https://www.openstreetmap.org/copyright` 한 줄을 유튜브 설명란·엔드카드 등에 넣는다.
- 랜드마크 실측 높이 override(블록 기본값): 파크원 타워1 333 m · NH금융타워(타워2) 256 m · Three IFC 284 m · Two IFC 175.5 m · One IFC 184.5 m · 63빌딩 249 m · 전경련회관 245 m · 하나증권빌딩(TP타워) 220 m · KRX한국거래소서울사무소 105 m.
