"""Tests of the workflow that builds Measure Twice on Windows: plain text
checks of its file."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "windows-build.yml"


def _text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def test_workflow_exists():
    assert WORKFLOW.is_file()


def test_manual_trigger_stays():
    assert "workflow_dispatch:" in _text()


def test_push_only_to_its_branch():
    text = _text()
    assert "  push:\n    branches:\n      - windows-build-ci\n" in text
    assert "pull_request:" not in text


def test_runs_on_windows():
    assert "runs-on: windows-latest" in _text()


def test_uses_uv_and_project_python():
    text = _text()
    assert "astral-sh/setup-uv@" in text
    assert '"3.14"' in text
    assert "uv sync" in text


def test_runs_tests_offscreen():
    text = _text()
    assert "QT_QPA_PLATFORM: offscreen" in text
    assert "uv run python -m pytest -q -p no:cacheprovider" in text


def test_builds_with_build_script():
    assert "uv run python packaging/build.py" in _text()


def test_builds_the_installer_with_inno_setup():
    text = _text()
    assert "packaging\\measure_twice.iss" in text
    assert "/DAppVersion=" in text


def test_uploads_the_installer_not_the_zip():
    text = _text()
    assert "actions/upload-artifact@" in text
    assert "dist/measure_twice-*-windows-*-setup.exe" in text
    assert "-windows-*.zip" not in text
    assert "windows-x86_64-setup.exe" in text
    assert "if-no-files-found: error" in text


def test_installer_script_installs_per_user():
    text = (ROOT / "packaging" / "measure_twice.iss").read_text(
        encoding="utf-8"
    )
    assert "PrivilegesRequired=lowest" in text
    assert "{autoprograms}" in text
    assert "{autodesktop}" in text
    assert "Flags: unchecked" in text
    assert "UninstallDisplayIcon" in text
    assert "SetupIconFile=..\\build\\icon\\measure_twice.ico" in text
