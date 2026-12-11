# 앵커 톤 보이스 랩 (#198)

| 프리셋 | instruct | gap | rate |
|---|---|---|---|
| anchor_default | `longform_render.VOICE_INSTRUCT` (현재 운영값) | 0.28 | 1.17 |
| anchor_news_calm | 저녁 뉴스 앵커처럼 차분하고 낮은 톤으로, 문장 끝을 단정하게 내려서 | 0.32 | 1.08 |
| anchor_news_firm | 속보를 전하는 뉴스 앵커처럼 또렷하고 단호하게, 핵심 숫자에 힘을 주어 | 0.20 | 1.15 |
| anchor_explain | 뉴스 해설 앵커처럼 신뢰감 있게, 시청자에게 설명하듯 자연스럽게 | 0.26 | 1.12 |

```
python -m studio.tools.anchor_voice_lab --selftest
python -m studio.tools.anchor_voice_lab --dry-run
python -m studio.tools.anchor_voice_lab --run
```

결과: `work/anchor_voice_lab/<프리셋>/sample_10s.wav`, `work/anchor_voice_lab/anchor_voice_report.json`.
운영 기본값은 anchor_default 그대로이며 이 랩은 비교용이다.
