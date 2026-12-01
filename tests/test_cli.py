import json
from unittest.mock import Mock

import pytest

from claude_geo_guard import cli, logs


def test_no_command_prints_guide_without_probing(monkeypatch, capsys):
    probe = Mock(side_effect=AssertionError("help must not probe the system"))
    monkeypatch.setattr(cli, "backend", probe)
    assert cli.main([]) == 0
    output = capsys.readouterr()
    assert "claude-geo-guard logs -f" in output.out
    assert "claude-geo-guard app" in output.out
    assert "bootstrap.py" not in output.out
    assert not output.err


def _write_log(isolated):
    target = logs.path(isolated)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        '2026-01-01T00:00:00Z {"event": "monitor_ready"}\n'
        '2026-02-01T00:00:00Z {"event": "runtime_check", "allowed": true, "reason": "ok"}\n'
    )


def test_logs_reads_the_runtime_file(isolated, capsys):
    _write_log(isolated)
    assert cli.main(["logs", "-n", "5"]) == 0
    output = capsys.readouterr().out
    assert "monitor_ready" in output
    assert "runtime_check" in output


def test_logs_json_and_since_filter(isolated, capsys):
    _write_log(isolated)
    assert cli.main(["logs", "--json", "--since", "2026-01-15"]) == 0
    entries = json.loads(capsys.readouterr().out)
    assert [entry["event"] for entry in entries] == ["runtime_check"]


def test_logs_interrupt_is_success(monkeypatch):
    monkeypatch.setattr(cli.logs, "follow", Mock(side_effect=KeyboardInterrupt))
    assert cli.main(["logs", "-f"]) == 0


@pytest.mark.parametrize("value", ["-1", "oops"])
def test_invalid_log_count_is_rejected(value, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["logs", "-n", value])
    assert error.value.code == 2
    assert "claude-geo-guard logs" in capsys.readouterr().err


def test_missing_log_file_is_not_an_error(isolated, capsys):
    assert cli.main(["logs"]) == 0
    assert capsys.readouterr().out.strip() == ""
