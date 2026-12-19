from sm.engines import blog, econ


def test_blog_cmd_never_publishes():
    c = blog.build_cmd("naver_1500", preflight=True)
    assert "--dry-run" in c and not blog.FORBIDDEN & set(c)


def test_econ_dry_run_lints_all_episodes():
    res = econ.dry_run()
    assert res and all(v == [] for v in res.values()), res
