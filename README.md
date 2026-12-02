# short-maker

AI 쇼츠 제작용 소재·대본 보관소입니다. 1호 소재는 **코멧 스프레이 밀대걸레**입니다.

## 1호 제품 — 9,300원! 코멧 스프레이 밀대걸레

- 판매가: **9,300원** (70% 할인, 만 원 미만)
- 구성: 본체 + 극세사 패드 5장 + 클리너
- 리뷰 4만 개 이상
- 파트너스 링크: https://link.coupang.com/a/i7SiU9JQZh

> 이 글/영상은 쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.

## 폴더 구조

```
input/
  01_mop_video.mp4   물걸레질 장면 영상 소재
  02_mop_photo.png   제품 사진 (본문용)
  03_mop_kit.png     밀대걸레 구성품 컷 (커버용)
script.json          내레이션 대본과 제품 정보
```

## script.json

| 필드 | 내용 |
| --- | --- |
| `product` | 제품명 (`9,300원! 코멧 스프레이 밀대걸레`) |
| `narration` | 쇼츠 내레이션 대본 전문 |

## 사용 방법

```bash
git clone https://github.com/jooyoul77/short-maker.git
cd short-maker
```

- `script.json`의 `narration`을 그대로 TTS로 읽히거나 자막으로 얹으면 됩니다.
- 영상은 `input/01_mop_video.mp4`를 배경으로, 제품 컷은 `input/02_mop_photo.png`·`input/03_mop_kit.png`를 인서트로 사용합니다.
- 고정댓글·설명란에 위 파트너스 링크와 대가성 문구를 함께 넣어 주세요.

## 주의

- 올린 파일에는 개인정보가 없습니다.
- 가격·할인율은 2026-12-01 기준이며 특가 종료 시 달라질 수 있습니다.

## 로컬 I2V (ComfyUI)

상품 사진 1장을 3~5초 클립으로 바꾸는 RTX 4070(12GB) 로컬 세팅은 [COMFYUI_LOCAL_GUIDE.md](COMFYUI_LOCAL_GUIDE.md)를 참고하세요.

## 프리미어 스타일 로컬 스튜디오 (전체 파이프라인)

Flow 없이 대본에서 1080×1920 MP4까지 끝내는 설계서와 Claude Code 실행 프롬프트는 [PREMIERE_OPEN_SOURCE_SPEC.md](PREMIERE_OPEN_SOURCE_SPEC.md)에 있습니다. 위 I2V 가이드가 "한 조각"이라면, 이 문서는 그 조각을 포함한 "전체 시스템"입니다.

## 바이럴 튜닝(Phase 11) — 기존 킷에 적용하기 (GPU 없이 가능)

```
python -m studio.cli preset --kit mop --preset-subtitle viral --preset-export viral_30fps
python -m studio.cli tts --kit mop            # +15%·무음 정리 (CPU·네트워크)
python -m studio.cli align --kit mop          # 자막 타이밍 다시
(GPU 렌더가 끝난 뒤 사용자가 직접) build → render
```

숫자·가격·핵심어는 노란색으로 자동 강조되고(viral 자막 프리셋), 훅은 첫 1.5초 팝업으로 뜹니다. 무음 정리를 끄려면 `tts --no-silence-trim`.
