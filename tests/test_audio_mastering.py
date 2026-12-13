from ai_gateway import audio_mastering as am


def test_announcer_filter_chain():
    f = am.get_announcer_filter()
    for part in ["highpass=f=80", "equalizer=f=200:t=q:w=1.2:g=2.5", "equalizer=f=3500:t=q:w=1.5:g=3.0",
                 "acompressor=threshold=-18dB:ratio=3.5:attack=10:release=120", "loudnorm=I=-14:TP=-1.5:LRA=7"]:
        assert part in f


def test_worker_uses_sonnet():
    import importlib.util
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "studio" / "worker.py").read_text(encoding="utf-8")
    assert '"--model", CLAUDE_DEFAULT_MODEL' in src and '"sonnet"' in src
    assert importlib.util  # noqa


def test_econ_anchor_filter_added_and_announcer_unchanged():
    f = am.get_econ_anchor_filter()
    for part in ["highpass=f=90", "equalizer=f=180:t=q:w=1.2:g=1.5", "equalizer=f=3200:t=q:w=1.4:g=3.0",
                 "equalizer=f=5200:t=q:w=1.6:g=2.0", "equalizer=f=900:t=q:w=1.2:g=-1.5",
                 "acompressor=threshold=-20dB:ratio=4:attack=5:release=100", "loudnorm=I=-14:TP=-1.5:LRA=6"]:
        assert part in f
    assert "highpass=f=80" in am.get_announcer_filter()
