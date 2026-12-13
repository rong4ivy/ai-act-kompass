import os

from kompass.envfile import load_env


def test_load_env_sets_missing_vars(tmp_path, monkeypatch):
    monkeypatch.delenv("KOMPASS_TEST_A", raising=False)
    monkeypatch.delenv("KOMPASS_TEST_B", raising=False)
    f = tmp_path / ".env"
    f.write_text('# comment\nKOMPASS_TEST_A="abc"\n\nKOMPASS_TEST_B= x y \nnot a line\n')
    load_env(f)
    assert os.environ["KOMPASS_TEST_A"] == "abc"
    assert os.environ["KOMPASS_TEST_B"] == "x y"


def test_existing_env_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("KOMPASS_TEST_A", "from-shell")
    f = tmp_path / ".env"
    f.write_text("KOMPASS_TEST_A=from-file\n")
    load_env(f)
    assert os.environ["KOMPASS_TEST_A"] == "from-shell"


def test_missing_file_is_fine(tmp_path):
    load_env(tmp_path / "nope.env")


def test_suite_never_sees_a_real_key():
    import os

    from typer.testing import CliRunner

    from kompass import cli

    CliRunner().invoke(cli.app, ["classify", " "])  # runs the callback that loads .env
    assert "MISTRAL_API_KEY" not in os.environ
