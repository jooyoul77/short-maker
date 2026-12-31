"""실험실 객관 점수(blog_auto/lab_score.py) 계약. 네트워크 0."""
from blog_auto import lab_score

TEXT = ("## 설치\n\n먼저 `apt install bareos` 를 실행해요. 설정 파일은 /etc/bareos/bareos-dir.conf 에 있어요. "
        "다음은 sudo systemctl restart bareos-fd 로 재시작해요. 2012년부터 개발됐고 지원 OS 는 3종이에요.\n\n"
        "## 비교\n\n라이선스는 AGPLv3 예요. 비용은 0원이에요. 서버 99대에서 쓴다는 말이 있어요.")
FACTS = "Bareos 2012년 오픈소스 3종 OS AGPLv3 라이선스 비용 0원"


def test_action_count_counts_commands_paths_and_flags():
    n = lab_score.action_count(TEXT)
    assert n >= 3                                   # `apt install ..`, /etc/.. 경로, sudo systemctl ..
    assert lab_score.action_count("그냥 좋은 도구예요. 많이 써요.") == 0


def test_num_grounded_ratio():
    r = lab_score.num_grounded_ratio(TEXT, FACTS)
    assert 0 < r < 1                                # 99 는 facts 에 없다
    assert lab_score.num_grounded_ratio("숫자 없는 글", FACTS) == 1.0


def test_score_has_all_keys():
    s = lab_score.score(TEXT, FACTS)
    assert set(s) == {"chars", "dup", "actions", "grounded", "hook"}
    assert s["chars"] > 0 and isinstance(s["dup"], int)


def test_hook_ok():
    assert lab_score.hook_ok("## 서론\n\n서버 99대가 멈추면 어떻게 될까요? 설명이 이어져요.") == 1
    assert lab_score.hook_ok("## 서론\n\n백업은 중요한 작업이에요. 그래서 합니다.") == 0
