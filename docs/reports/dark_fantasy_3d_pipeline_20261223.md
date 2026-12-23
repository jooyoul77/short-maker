# 다크 판타지 3D 파이프라인 점검 (2026-12-23, #96057)

대상: Deckwardens / 숏필름 공용. 원칙: 오리지널만, 기존 상용 IP·캐릭터 복제 금지.
**범위 주의**: 아래 2장은 공식 저장소·HF 메타데이터 조회(2026-12-23)와 이 PC 사양 확인까지다. 모델 설치·추론은 하지 않았다(실제 VRAM·속도는 미측정). 실측은 5장 절차로 따로 한다.

## 1. PBR 팩
- 위치 `assets/cc0_dark_fantasy_pbr/` (이미지 약 52MB는 로컬 전용, `manifest.json` 만 git). 재수집 `python tools/fetch_dark_fantasy_pbr.py`.
- 전부 Poly Haven CC0, 2K jpg(albedo·normal_gl·roughness·arm). ambientCG 는 쓰지 않았다.

| 슬롯 | Poly Haven ID | 비고 |
|---|---|---|
| rusted_iron | metal_grate_rusty | 녹슨 철 격자. 판재형이 필요하면 ambientCG Rust 계열 추가 |
| cracked_stone | rock_boulder_cracked | 금간 바위 |
| worn_leather | brown_leather | 낡은 가죽 |
| dark_ground | burned_ground_01 | 그을린 흙·숯 |
| charred_wood | dark_wood | 어두운 나무(탄 나무는 아님, 색 보정 필요) |

- ComfyUI 타일링·Normal/Roughness 추출 안내 1장: 팩 안 `COMFYUI_TILING.md`(로컬).

## 2. Pixal3D / TRELLIS.2 공급망·라이선스
| 항목 | 라이선스 | 판정 |
|---|---|---|
| microsoft/TRELLIS.2 (코드, TRELLIS.2-4B 가중치) | MIT | 사용 가능 |
| TencentARC/Pixal3D (코드, HF 가중치) | MIT (LICENSE·NOTICE 확인, 영역 제한 문구 없음) | 사용 가능 |
| Pixal3D 의존 TRELLIS.2·Direct3D-S2·MoGe | MIT | OK |
| Pixal3D 의존 dinov2 | Apache-2.0 | OK |
| **briaai/RMBG-2.0** (배경 제거, pipeline.json 기본값) | bria-rmbg-2.0 (비상업) | **교체 필수**. 입력을 직접 누끼 따거나 BiRefNet(ZhengPeng7, MIT)로 대체 |
| facebook/dinov3-vitl16 (TRELLIS.2·Pixal3D pipeline.json 이 지정) | Meta DINOv3 라이선스(gated, 승인 필요) | 약관 직접 읽고 승인 후 사용. 불확실하면 보류 |
| nvdiffrast·nvdiffrec | NVIDIA 별도 라이선스(비상업 연구 조항 가능성) | 렌더·PBR 베이크 단계에서 약관 확인 전까지 쓰지 않는다 |
| Hunyuan3D 계열 | Tencent 커뮤니티 라이선스(EU·영국·**한국 제외**) | **제외**(요청대로, 기억 기준. 이번에 재조회 안 함) |

- 주의: ComfyUI-Pixal3D(PozzettiAndrea) 저장소 설명에 "Academic-only model license" 라고 적혀 있으나 공식 HF 카드·LICENSE 는 MIT 다. 서로 어긋나므로 **래퍼가 아니라 공식 저장소만** 쓰고, 래퍼 사용 전에 작성자에게 확인한다.
- 결론: 모델 자체는 MIT 로 0원이지만, **RMBG-2.0 교체 + DINOv3 약관 승인 + nvdiffrast 약관 확인** 3건이 풀려야 상업(유튜브 수익화) 사용이 안전하다.

## 3. RTX 4070(12GB) 구동 가능성
- 이 PC: RTX 4070 **SUPER** 12GB(요청서의 4070과 다름), RAM 31GB, D: 여유 163GB, 드라이버 CUDA 13.3. nvcc(CUDA Toolkit) 와 blender 는 PATH 에 없음.
- TRELLIS.2 공식: **24GB 이상 GPU 필요**(A100·H100 검증), flash-attn 기본. 12GB 공식 지원 없음.
- Pixal3D 공식: `--low_vram`(모델을 단계별로 올렸다 내림, 기본 해상도 1024, 필요 시 `--resolution`), `ATTN_BACKEND=sdpa` 로 flash-attn 없이 가능.
- 커뮤니티 ComfyUI 래퍼(Saganaki22, MIT): `vram_mode=hybrid_low_vram`/`native_low_vram`, `1024_cascade`. 12GB 에서 strict NAF 가 OOM 나면 `naf_target_size` 256→128 또는 `naf_mode=fallback_if_missing`. Windows 는 NATTEN 휠 버전 일치 필요(Ampere sm86 휠 예시만 있고 4070=Ada sm89 는 소스 빌드 가능성 큼).
- 12GB 권장 순서(미실측 가설): ① 512 해상도로 파이프라인 동작 확인 → ② `low_vram` + 1024 → ③ 1536 은 시도하지 않는다. 시스템 RAM 31GB 로 오프로드 가능하나 느려진다.
- 양자화(fp8·GGUF): 공식 제공 없음. 커뮤니티 `pixal3d.cpp`(GGML) 같은 포크가 있으나 검증 전. 본 점검에서는 "공식 지원 아님"으로 둔다.

## 4. 필요 디스크
| 구성 | 용량 |
|---|---|
| TRELLIS.2-4B 체크포인트(HF 합계) | 약 16.2GB |
| Pixal3D 체크포인트(HF 전체, 단일뷰+멀티뷰) | 약 46GB (단일뷰 1024만 쓰면 약 17GB: shape 5.55 + tex 5.55 + ss_flow 5.36 + 디코더 약 2.1) |
| DINOv3 ViT-L, RMBG/BiRefNet | 각 약 1~2GB |
| 파이썬 환경(torch·CUDA 휠·NATTEN 등) | 약 10~15GB |
| 합계(단일뷰만) | 약 35~40GB. 전부 받으면 약 65GB. 현재 D: 여유 163GB 로 충분 |

## 5. 실측 절차(다음 단계, 별도 승인 후)
1. `D:\ComfyUI` 와 분리된 새 venv 에 Pixal3D 만 설치(기존 ComfyUI 환경 오염 방지).
2. `nvidia-smi -l 1` 로깅하며 512 → 1024 `--low_vram` 순서로 추론, 피크 VRAM·시간·실패 로그를 이 문서에 추가.
3. GPU 렌더 중이 아닐 때만 실행.

## 6. Mixamo(무료) 리깅·모션 5단계
Mixamo(Adobe 계정 로그인 필요 = 계정 로그인이라 1탭 컨펌 대상). 약관상 사용자가 만든 캐릭터에 모션 적용은 가능하나 모션 파일 단독 재배포는 불가.
1. **업로드 준비**: 생성 메시를 Blender 에서 정리(단일 메시, 스케일 적용, T포즈, 약 5만 폴리 이하, 텍스처 포함). `OBJ` 또는 `FBX` 로 내보내기(T포즈 정면 +Y 전방).
2. **자동 리깅**: Mixamo 에 업로드 → 턱·손목·팔꿈치·무릎·사타구니 마커 지정 → Auto-Rigger(Skeleton LOD 기본) 실행, 회전 미리보기로 변형 확인.
3. **모션 선택·다운로드**: 걷기(Walking)·공격(예: Sword Slash, Punch) 선택, In Place 체크(걷기), FBX Binary, With Skin 은 첫 파일만, 이후는 Without Skin. 30 FPS.
4. **Blender 임포트**: FBX 임포트 → Armature 하나로 유지, 액션들을 NLA 로 정리, 텍스처 연결(알베도 sRGB, normal·roughness Non-Color). 본 이름 `mixamorig:` 접두사는 그대로 둔다(리타겟 편의).
5. **검수·반출**: 관절 꼬임·발 미끄러짐 확인 → 루프 구간 맞춤 → 숏필름은 렌더, Deckwardens 는 glb/fbx 로 반출. 결과물은 오리지널 캐릭터만(기존 상용 IP 닮은 형태 금지).

## 7. 후속 승인 필요
- DINOv3 gated 승인(계정 로그인), 모델 약 20~40GB 다운로드·설치, Mixamo 로그인.
