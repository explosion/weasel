import pytest
from click import NoSuchOption

from weasel.util import get_hash, make_tempdir, parse_config_overrides


def test_make_tempdir_cleans_up_on_exception():
    created_path = None
    with pytest.raises(RuntimeError, match="boom"):
        with make_tempdir() as tmp_dir:
            created_path = tmp_dir
            (tmp_dir / "file.txt").write_text("data", encoding="utf8")
            assert tmp_dir.exists()
            raise RuntimeError("boom")
    assert created_path is not None
    assert not created_path.exists()


def test_make_tempdir_cleans_up_on_system_exit():
    created_path = None
    with pytest.raises(SystemExit):
        with make_tempdir() as tmp_dir:
            created_path = tmp_dir
            (tmp_dir / "file.txt").write_text("data", encoding="utf8")
            raise SystemExit(1)
    assert created_path is not None
    assert not created_path.exists()


def test_parse_config_overrides_preserves_double_dash_in_value():
    args = ["--vars.cmd=python --version", "--vars.flag=--verbose"]
    overrides = parse_config_overrides(args, env_var=None)
    assert overrides == {
        "vars.cmd": "python --version",
        "vars.flag": "--verbose",
    }
    assert args == ["--vars.cmd=python --version", "--vars.flag=--verbose"]


def test_parse_config_overrides_rejects_top_level_with_dot_in_value(monkeypatch):
    with pytest.raises(NoSuchOption):
        parse_config_overrides(["--top=foo.bar"], env_var=None)

    monkeypatch.setenv("WEASEL_TEST_OVERRIDES", "--top=foo.bar")
    with pytest.raises(SystemExit):
        parse_config_overrides([], env_var="WEASEL_TEST_OVERRIDES")


def test_get_hash_with_generator_exclude():
    data = {"a": 1, "b": 2, "c": 3}
    expected = get_hash(data, exclude=["b", "c"])
    actual = get_hash(data, exclude=(k for k in ["b", "c"]))
    assert actual == expected
    assert actual == get_hash({"a": 1})
