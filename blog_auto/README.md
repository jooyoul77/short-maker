# blog_auto
제미나이(작성)·Ollama(검수)·Python(실행)으로 네이버 3편·토 매거진·구글 블로거를 자동 발행. 기본은 드라이런, 스케줄러만 `--publish`. 자세히는 `docs/blog-auto.md`.
```
studio\.venv\Scripts\python.exe -m blog_auto.run --slot naver_1030 --dry-run
studio\.venv\Scripts\python.exe -m blog_auto.feedback --add "룰" --scope all
studio\.venv\Scripts\python.exe -m blog_auto.selftest --no-claude
```
