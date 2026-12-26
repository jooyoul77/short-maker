import json, sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import etoland_npay_collector as m


def test_profile_dir_for(tmp_path):
    ls = tmp_path / "Local State"
    ls.write_text(json.dumps({"profile": {"info_cache": {"Default": {"name": "주열"}, "Profile 1": {"name": "보경"}}}}), encoding="utf-8")
    assert m.profile_dir_for("주열", ls) == "Default"
    with pytest.raises(m.Stop):
        m.profile_dir_for("없음", ls)


def test_launch_cmd_no_debug_port():
    cmd = m.launch_cmd("Default")
    assert "--new-window" in cmd and "--profile-directory=Default" in cmd
    assert cmd[-1] == "https://pay.naver.com/home"
    assert not any("remote-debugging" in c for c in cmd)
