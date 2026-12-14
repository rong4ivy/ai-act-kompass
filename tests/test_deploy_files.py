"""Static checks of the deployment files: the properties that matter for safety."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_dockerfile_runs_as_non_root_without_secrets():
    df = (ROOT / "Dockerfile").read_text()
    assert "\nUSER " in df and "USER root" not in df.split("\nUSER ")[-1]
    assert "MISTRAL_API_KEY" not in df
    assert "HF_HUB_OFFLINE=1" in df  # no model downloads at runtime
    assert "kompass index" in df
    ignore = (ROOT / ".dockerignore").read_text().split()
    assert {".env", ".venv", "data/raw", ".git"} <= set(ignore)


def test_compose_keeps_key_out_of_the_image_and_trusts_only_caddy():
    compose = yaml.safe_load((ROOT / "deploy/compose.yaml").read_text())
    app = compose["services"]["kompass"]
    assert app["env_file"] == [".env"]
    assert app["environment"]["KOMPASS_TRUST_PROXY"] == "1"
    assert "ports" not in app  # only reachable through Caddy
    assert compose["services"]["caddy"]["ports"] == ["80:80", "443:443", "443:443/udp"]


def test_caddy_streams_and_sets_hsts():
    caddy = (ROOT / "deploy/Caddyfile").read_text()
    assert "aiactkompass.eu" in caddy and "www.aiactkompass.eu" in caddy
    assert "flush_interval -1" in caddy  # server-sent events must not be buffered
    assert "Strict-Transport-Security" in caddy


def test_ci_runs_lint_and_both_test_suites():
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    steps = " ".join(str(s.get("run", "")) for s in ci["jobs"]["test"]["steps"])
    assert "ruff check" in steps and "pytest" in steps and "npm test" in steps


def test_cloud_run_stays_in_free_tier_and_keeps_key_in_secret_manager():
    sh = (ROOT / "deploy/cloudrun.sh").read_text()
    for flag in ("--min-instances 0", "--max-instances 1", "--region \"$REGION\"",
                 "--set-secrets MISTRAL_API_KEY=mistral-api-key:latest", "--port 8000"):
        assert flag in sh, flag
    assert 'REGION="${REGION:-europe-west1}"' in sh  # EU; supports custom domains
    assert "MISTRAL_API_KEY=" not in sh.replace("MISTRAL_API_KEY=mistral-api-key", "")
    ignore = (ROOT / ".gcloudignore").read_text()
    assert "#!include:.gitignore" in ignore and ".env" in ignore and ".git" in ignore


def test_personal_imprint_details_stay_out_of_git():
    sh = (ROOT / "deploy/cloudrun.sh").read_text()
    assert "--env-vars-file deploy/env.yaml" in sh
    assert "deploy/env.yaml" in (ROOT / ".gitignore").read_text().split()
    example = yaml.safe_load((ROOT / "deploy/env.example.yaml").read_text())
    assert {"KOMPASS_IMPRINT_NAME", "KOMPASS_IMPRINT_ADDRESS", "KOMPASS_IMPRINT_EMAIL",
            "KOMPASS_TRUST_PROXY"} <= set(example)
