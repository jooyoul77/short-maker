# 차녹 CHANOK (@chanok10101) 순수 블렌더 레시피 분석 (2026-12-24 작성)

## 수집 결과 (정직 보고)
- 스캔: `/shorts` 51편 + `/videos` 10편 = **61편** (yt-dlp, 메타데이터만. 영상 파일 다운로드·재배포 없음).
- **공개 자막 0편, 설명란에 수치 0편** (설명란은 해시태그·BGM 저작권·챕터 타임스탬프뿐). 쇼츠는 화면 시연형이라 텍스트로 수치가 남지 않는다.
- 따라서 **영상에서 직접 확인된 수치는 쿠션 1건**(주열님 #97320 전달값)뿐. 나머지는 기법 이름·주제만 확인, 수치는 "수치 미확인". 추측으로 채우지 않았다.
- 수치 확보 방법(후속): 영상 프레임 육안 판독 또는 주열님이 편별 수치 전달. 확인되면 이 표를 갱신한다.
- 원본 URL 형식: `https://www.youtube.com/shorts/<ID>` (롱폼은 `watch?v=<ID>`).

## 1. 천/쿠션/이불 (Cloth)
| 기술명 | 수치/단계 | 쓰임새 | 원본 |
|---|---|---|---|
| 블렌더 쿠션 모델링 | **Subdivide=20 → Cloth → Pressure=3 → Gravity=0** (확인, #97320) | 침실 쿠션·베개 | shorts/09GLBdNgvPo (조회 12.4k) |
| 블렌더 천 주름 모델링 | 수치 미확인 (Cloth 계열 추정 금지) | 침실 이불·커튼 | shorts/Z1ffjLsYguk |
| 블렌더 털 모델링 | 수치 미확인 | 캐릭터 | shorts/Xww0AtqAYVg |

## 2. 모디파이어/모델링 (Bevel/Subdiv/Array/Displace)
모두 **수치 미확인**(주제만 확인). 주제 → 쓰임새.
| 기술명 | 쓰임새 | 원본 |
|---|---|---|
| 하트 모델링 | 캐릭터 소품 | shorts/NaCbC-S1rYI (9.4k) |
| 딸기 모델링 | 주방 | shorts/9zeqthXjZeQ (15.1k) |
| 크림/소프트·스쿱 아이스크림/콘/쿠키/크로와상/바게트/롤케이크 | 주방·베이커리 | shorts/tq3L3tOFW8Q, bDQf1ScPkCA, xOBSA8I6UqU, DCFSaDSnoG4, kDHP2gNJA6c, 1VX1AKux1MA, 1rPOb7E3FuI, rJOCbNiyN5c |
| 포크·원형 테이블·바구니 | 주방·침실 소품 | shorts/myYHBjkZns4, ShvhHpgsHNU, BCvOyK7445Y |
| 철조망 프레임 | 던전·성 | shorts/Ef34hfO88Wo |
| 크롬타입 장식 | 성·장식 | shorts/Ru4oCrbjtrA (10.6k) |
| 그리는 대로 무늬(Grease→Curve 추정 아님, 미확인) | 장식 | shorts/GYpbv_oFCZc |
| 아웃라인 만들기 | 캐릭터 툰 | shorts/Sm_6ipmErao |
| 나뭇잎·소스·디테일 모델 | 정원·주방 | shorts/QXx2aN5UR6E, JiViZ7nJCm4, XDy_7T7634M |
| 편집 팁: 한 칸씩 띄어 선택 / 버텍스 원형 정렬 / 원하는 면 연결 / 각 면 한 번에 안쪽 뽑기 | 공통 | shorts/YaSTAV8E3iE, z17MHj4yHWc, QPzGDxfbqz8, VgrIuvT5Td4 |
| 3단계 모델링 공식 (롱폼, 챕터: 1·2·3단계 공식→화분→새싹) | 공통 | watch?v=1OU8c74lNWQ |
| 기초 롱폼(변형법·우유곽 모델링 12:12) | 공통 | watch?v=gVteZaQGry0 (조회 262k) |

## 3. 셰이더/텍스처/PBR
| 기술명 | 수치 | 쓰임새 | 원본 |
|---|---|---|---|
| 한 오브젝트에 머티리얼 여러 개 | 미확인 | 공통 | shorts/Pm8q0d6z-eM |
| 그라데이션 노드 | 미확인 | 배경·캐릭터 | shorts/OvE2d5Plfss |
| 나무 질감 | 미확인 | 침실·주방 가구 | shorts/-HQaJzO7xio |
| 스티커 붙이기 | 미확인 | 소품 | shorts/gAnYFCzQmTE (7.8k) |
| 오브젝트 채색법 / 텍스처 활용법 | 미확인 | 공통 | shorts/ke58s-AW3h4 (23k), gLADJVMLjwI |

## 4. 조명/그림자/AgX
| 기술명 | 수치 | 쓰임새 | 원본 |
|---|---|---|---|
| 블렌더 조명 | 미확인 | 공통 | shorts/vw6qv_lqzDw |
| HDRI 활용법 (Poly Haven) | 미확인 | 실내 조명 | shorts/4xgp-4QqeiI |
| AgX | 채널에서 언급 확인 못함 | - | - |

## 5. 카메라/연출
| 기술명 | 수치 | 쓰임새 | 원본 |
|---|---|---|---|
| 블렌더 카메라 | 미확인 | 공통 | shorts/xDfOg5BvRTk |
| 렌더링 / 배경 투명화 | 미확인 | 출력 | shorts/DA-AupeSl6A, 76YMShe1Nmk |
| 동굴 속 작은 바다(작품) | 미확인 | 던전 연출 참고 | watch?v=7m0ASlSsgis |

## 제외(비실무): 설치·화면구성·조작 기초, 장비 광고(XPPen), Tripo AI, 강의 광고, 사이트 소개, 치이카와 리뷰.

## 레시피 수
- 수치 확인 1건(쿠션), 주제 확인(수치 미확인) 약 35건.
