import pytest

from gu_pipeline.__main__ import main


def test_help_does_not_list_pilot_commands(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "pilot" not in capsys.readouterr().out


@pytest.mark.parametrize("cmd", ["pilot-pack", "pilot-merge"])
def test_pilot_commands_are_unknown(cmd, capsys):
    with pytest.raises(SystemExit) as e:
        main([cmd])
    assert e.value.code != 0
