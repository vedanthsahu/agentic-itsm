"""The whole API must load when optional services are not configured."""
import os
import pathlib
import subprocess
import sys

import pytest


def test_app_loads_without_usable_aws_credentials(tmp_path):
    """an AWS client was created while loading the code, so an AWS problem stopped the whole API."""
    pytest.importorskip("atlassian")
    # A client cannot be created from this profile, because it refers to one that does not exist.
    aws_config = tmp_path / "config"
    aws_config.write_text("[default]\nrole_arn = arn:aws:iam::123456789012:role/x\nsource_profile = missing\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("AWS_")}
    env |= {"AWS_CONFIG_FILE": str(aws_config), "AWS_SHARED_CREDENTIALS_FILE": str(tmp_path / "none"),
            "OPENAI_API_KEY": "not-a-key", "PYTHONIOENCODING": "utf-8"}
    code = "import main; print(sorted(r.path for r in main.app.routes))"
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, encoding="utf-8",
                            cwd=pathlib.Path(__file__).parent.parent, timeout=600)
    assert result.returncode == 0, result.stderr[-2000:]
    for path in ("/ask", "/query", "/asksnowlive", "/asksnowoffline", "/upload", "/health/ready"):
        assert f"'{path}'" in result.stdout
