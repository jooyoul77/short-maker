import numpy as np
import vtuber_overlay as v


def test_mouth_states_follow_volume():
    rms = np.array([0, 0, .02, .02, .5, .5, .9, .9, .9, 0, 0, 0], np.float32)
    st = v.mouth_states(rms)
    assert st[0] == 0 and st[-1] == 0
    assert st.max() == 2 and set(st) <= {0, 1, 2}


def test_blink_interval_and_duration():
    b = v.blink_frames(30 * 60, 30)
    starts = np.flatnonzero(b[1:] & ~b[:-1])
    gaps = np.diff(starts) / 30
    assert gaps.min() >= 2.9 and gaps.max() <= 5.2
    assert 3.5 <= b.sum() / len(starts) <= 5.5


def test_bounce_range():
    bo = v.bounce_px(300, 30)
    assert bo.min() == 0 and bo.max() <= 3 and bo.max() >= 2


def test_sprites_same_size():
    sizes = {k: v.Image.open(v.SPRITES / f"{k}.png").size for k in (*v.STATES, "eyes_closed")}
    assert len(set(sizes.values())) == 1
