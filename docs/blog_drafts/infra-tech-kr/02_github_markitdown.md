---
status: DRAFT_UNPUBLISHED
blog: infra-tech-kr.blogspot.com
slot: blogger_0800
source_task: "#8055627081"
publish: false
---
# GitHub 오픈소스 1선: microsoft/markitdown, 문서를 마크다운으로 바꿔 AI에 먹이기

## 메타
- 제목 후보: ① PDF·워드·엑셀을 마크다운으로, markitdown 써 보기 ② 문서 자동화 첫걸음, MarkItDown ③ 회사 문서를 LLM용으로 바꾸는 1줄 명령
- 확인 수치(2026-12-25, GitHub API): 스타 약 20.4만, MIT 라이선스, 최신 v0.1.10(2026-12-03)
- 공식: https://github.com/microsoft/markitdown
- 참고 영상: [MarkItDown Tutorial: Any Document to Markdown for AI](https://www.youtube.com/watch?v=NaT5uJCHtv4) (Tech On Cue)
- 대안 후보 headroomlabs-ai/headroom(v0.46.0, Apache-2.0, 스타 약 8.3만)은 다음 편으로 보류.

## 본문

보고서 PDF, 엑셀 표, 발표 자료를 AI에게 읽혀야 할 때가 많습니다. 그냥 붙여넣으면 표가 깨지고 서식이 날아가죠. 이럴 때 쓰는 도구가 마이크로소프트의 오픈소스 **MarkItDown**입니다. MIT 라이선스이고, 이 글을 쓰는 시점 최신 버전은 v0.1.10입니다.

### 설치
공식 README 기준으로 파이썬 환경에서 아래처럼 설치합니다.

```bash
pip install 'markitdown[all]'
```

필요한 형식만 깔 수도 있습니다.

```bash
pip install 'markitdown[pdf, docx, pptx]'
```

### 명령줄 사용
```bash
markitdown report.pdf > report.md
markitdown report.pdf -o report.md
```
파이프도 됩니다. `cat report.pdf | markitdown` 형태입니다.

### 지원 형식
README에 적힌 선택 의존성만 봐도 PowerPoint, Word, Excel, PDF, Outlook 메일, 오디오(wav·mp3) 전사, 유튜브 자막까지 범위가 넓습니다.

### 이런 데 쓰면 좋습니다
1. **사내 문서 정리**: 흩어진 docx·pptx를 마크다운으로 바꿔 검색용 위키에 넣기
2. **LLM 입력 전처리**: 표와 제목 구조가 살아 있어 요약 품질이 안정적입니다.
3. **일괄 변환**: 폴더를 반복문으로 돌려 `.md`를 만들어 두기

```bash
for f in docs/*.pdf; do markitdown "$f" -o "out/$(basename "$f" .pdf).md"; done
```

### 주의할 점
- 스캔본 PDF는 텍스트가 없어 그대로는 안 됩니다. README의 OCR 플러그인(markitdown-ocr)이나 별도 OCR이 필요합니다.
- 플러그인은 기본 꺼짐이고 `--use-plugins`로 켭니다.
- 외부에 못 내보낼 문서는 로컬에서만 변환하고, LLM 연동 옵션을 쓸 때는 어디로 데이터가 가는지 먼저 확인하세요.

### 마무리
설치 한 줄, 명령 한 줄이면 시험해 볼 수 있습니다. 가장 자주 쓰는 문서 하나로 변환 결과를 비교해 보세요. 표가 어떻게 나오는지만 봐도 쓸지 말지 판단이 섭니다.

## 검수 메모
- 직접 변환 실측 결과(표 깨짐 여부 등) 한 줄 추가 후 발행 권장. 현재는 README 기준.
