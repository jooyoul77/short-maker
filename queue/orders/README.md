# queue/orders (GitHub 이중화 큐)

구글 드라이브 접근이 막혔을 때를 위한 대체 주문함. 워커(`python -m studio.worker`)가 5분마다 `git fetch/pull` 로 확인한다.

- `*.json` : 주문서 (드라이브 `orders\` 와 같은 형식)
- `*.txt`  : 지시서 (워커를 `--bridge` 로 켠 경우에만 실행)
- 워커를 처음 켤 때 이미 있던 파일은 실행하지 않고, 이후 새로 올라온(또는 내용이 바뀐) 파일만 실행한다.
- 실행 없이 확인: `python -m studio.worker --git-dry-run`
- 결과: `output/worker/gitq/rendered/` (드라이브가 살아 있으면 그쪽 `rendered\` 에도 복사)
