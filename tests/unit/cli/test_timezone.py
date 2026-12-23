from configparser import ConfigParser

import pytest

from tgl import utils
from tgl.cli import commands


@pytest.fixture
def run_with_config(run, tmp_path, mocker):
    path = tmp_path / "tglrc"
    path.write_text("[version]\nversion = 2.0.0\n\n[options]\ntz = UTC\n", encoding="utf-8")
    mocker.patch("requests.sessions.Session.request", side_effect=AssertionError("Unexpected Toggl API call"))

    def execute(*args):
        # Each invocation must load what the preceding one actually wrote to disk.
        utils.Config.cache.pop(str(path), None)
        code, stdout, stderr = run("--config", str(path), *args, config=None)
        return code or 0, stdout, stderr

    return execute, path


@pytest.mark.parametrize("tz", ["Europe/Berlin", "local"])
def test_timezone_saves_and_is_shown_on_next_invocation(run_with_config, tz):
    execute, path = run_with_config

    code, out, err = execute("config", "timezone", tz)

    assert (code, out, err) == (0, f"Timezone successfully set to '{tz}'\n", "")
    saved = ConfigParser()
    saved.read(path)
    assert saved.get("options", "tz") == tz
    assert execute("config", "timezone") == (0, f"Current timezone: {tz}\n", "")


def test_saved_timezone_is_used_to_parse_a_later_commands_date(run_with_config, mocker):
    execute, _ = run_with_config
    assert execute("config", "timezone", "Europe/Berlin")[0] == 0
    get_entries = mocker.patch.object(commands, "get_entries", return_value=[])

    assert execute("ls", "--start", "2027-01-02 10:00")[0] == 0

    start = get_entries.call_args.kwargs["start"]
    assert (start.timezone_name, start.hour) == ("Europe/Berlin", 10)


@pytest.mark.parametrize("invalid", ["Not/A_Timezone", ""])
def test_invalid_timezone_returns_an_error_without_rewriting_config(run_with_config, invalid):
    execute, path = run_with_config
    original = path.read_bytes()

    code, out, err = execute("config", "timezone", invalid)

    assert code == 1
    assert out == ""
    assert err == f"Invalid timezone: {invalid!r}.\n"
    assert path.read_bytes() == original


def test_toggl_default_removes_the_override_and_can_be_shown_offline(run_with_config):
    execute, path = run_with_config

    assert execute("config", "timezone", "Not/A_Timezone", "--toggl-default") == (
        0,
        "Successfully restored the timezone to Toggl's setting\n",
        "",
    )
    saved = ConfigParser()
    saved.read(path)
    assert not saved.has_option("options", "tz")
    assert execute("config", "timezone") == (0, "Current timezone: ==Toggl's default setting==\n", "")
