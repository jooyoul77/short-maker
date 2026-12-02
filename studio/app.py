"""웹 스튜디오 진입점: python -m studio.app  ->  http://127.0.0.1:8100"""
from __future__ import annotations

import sys

HOST = "127.0.0.1"   # 외부 접속 금지 (스펙 §10-2): 0.0.0.0 으로 바꾸지 말 것
PORT = 8100


def main() -> int:
    import uvicorn

    from studio.core.paths import ROOT
    from studio.server.api import create_app

    app = create_app()
    print(f"short-maker studio  ->  http://{HOST}:{PORT}   (프로젝트 {ROOT})", flush=True)
    print(f"  이전 서버가 남긴 작업 {app.state.recovered}개를 interrupted 로 정리했습니다." if app.state.recovered else
          "  남아 있던 작업 없음", flush=True)
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
