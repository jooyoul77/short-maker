"""GitHub 단일 큐 + 상태 머신 + 독립 워치독 (#190)."""
if __name__ == "queue":
    # studio/ 가 sys.path 맨 앞이면(streamlit run studio/app.py 등) 이 폴더가 표준 라이브러리 `queue` 를 가린다 -> 표준 모듈을 대신 싣는다.
    import importlib.util as _u
    import os as _os
    import sysconfig as _sc

    _spec = _u.spec_from_file_location("queue", _os.path.join(_sc.get_paths()["stdlib"], "queue.py"))
    _mod = _u.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
    __all__ = _mod.__all__
