# LLM 모듈 스펙 템플릿 (작업 지시서 #156)
module: <최종 목적지 경로>
allowed_imports: <쉼표 목록>
max_lines: <정수>
min_tests: <정수>
python: 3.11+
stdlib_only: true

## 목적
이 모듈이 하는 일을 2~3줄로 적는다. 다른 파일과 얽히지 않는 독립 모듈 1개만.

## 공개 함수(시그니처 원문)
- `def name(arg: type, *, kw: type = default) -> type`
  (시그니처를 글자 그대로 적는다. 계약 검사가 인자 이름을 비교한다.)

## 입출력 예
테스트에 그대로 쓸 입력과 기대 출력을 적는다.

## 참고 파일 시그니처
참고할 기존 함수의 시그니처만 붙인다(전체 코드 금지).

## 금지
- allowed_imports 밖 import 금지. torch·numpy·requests·subprocess·os 금지.
- 네트워크·GPU·환경변수·절대경로 금지. eval/exec/__import__ 금지. print 금지.
- 확실하지 않은 API 를 지어내지 말고 NotImplementedError 로 남길 것.
- 테스트는 tmp_path 만 쓴다.
- 테스트 파일에서도 필요한 stdlib import(`math` 등)를 빠뜨리지 말 것.

## 출력 형식
`# === MODULE ===` 아래 ```python 블록 하나, `# === TEST ===` 아래 ```python 블록 하나. 다른 말 금지.
