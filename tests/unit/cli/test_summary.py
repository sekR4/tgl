from types import SimpleNamespace

import pendulum
import pytest
from click.testing import CliRunner

from tgl.cli import commands


def entry(year, month, day, seconds, *, hour=12):
    return SimpleNamespace(start=pendulum.datetime(year, month, day, hour, tz="UTC"), duration=seconds)


@pytest.fixture
def fixed_today(mocker):
    return mocker.patch.object(commands.pendulum, "today", return_value=pendulum.datetime(2027, 3, 2, tz="UTC"))


def run_report(config, argv):
    result = CliRunner().invoke(commands.cli, argv, obj={"config": config}, catch_exceptions=False)
    assert result.exit_code == 0, result.output
    return result.output


@pytest.mark.parametrize(
    ("date_format", "expected"),
    [
        ("MM/DD/YYYY", ["02/01/2027", "01/02/2027", "12/30/2026"]),
        ("DD/MM/YYYY", ["01/02/2027", "02/01/2027", "30/12/2026"]),
        ("YYYY-MM-DD", ["2027-02-01", "2027-01-02", "2026-12-30"]),
        ("YYYY", ["2027", "2027", "2026"]),
    ],
)
def test_sum_sorts_dates_not_labels(mocker, config, fixed_today, date_format, expected):
    config.date_format = date_format
    config.tz = "UTC"
    mocker.patch.object(
        commands, "get_entries", return_value=[entry(2026, 12, 30, 60), entry(2027, 2, 1, 180), entry(2027, 1, 2, 120)]
    )

    rows = [tuple(line.split()) for line in run_report(config, ["sum", "--show-total"]).splitlines()[1:]]

    assert rows == [("total", "0:06:00"), *zip(expected, ["0:03:00", "0:02:00", "0:01:00"], strict=True)]


def test_sum_groups_in_configured_timezone_and_preserves_relative_labels(mocker, config, fixed_today):
    config.date_format = "DD/MM/YYYY"
    config.tz = "America/Los_Angeles"
    mocker.patch.object(
        commands,
        "get_entries",
        return_value=[entry(2027, 3, 2, 60, hour=1), entry(2027, 3, 2, 120), entry(2027, 3, 1, 180)],
    )

    rows = [line.split() for line in run_report(config, ["sum", "--show-total"]).splitlines()[1:]]

    assert rows == [["total", "0:06:00"], ["today", "0:02:00"], ["yesterday", "0:04:00"]]


def test_goal_uses_today_even_when_yesterdays_formatted_date_sorts_first(mocker, config, fixed_today):
    fixed_today.return_value = pendulum.datetime(2027, 2, 1, tz="UTC")
    mocker.patch.object(commands.pendulum, "tomorrow", return_value=pendulum.datetime(2027, 2, 2, tz="UTC"))
    config.date_format = "DD/MM/YYYY"
    config.tz = "UTC"
    mocker.patch.object(commands, "get_entries", return_value=[entry(2027, 1, 31, 120), entry(2027, 2, 1, 60)])
    mocker.patch.object(commands.time, "sleep", side_effect=AssertionError("Goal should already be reached"))

    assert "Goal reached" in run_report(config, ["goal", "1m", "--no-notification"])


def test_goal_does_not_treat_a_matching_label_as_today(mocker, config, fixed_today):
    mocker.patch.object(commands.pendulum, "tomorrow", return_value=pendulum.datetime(2027, 3, 3, tz="UTC"))
    config.date_format = "YYYY"
    config.tz = "UTC"
    mocker.patch.object(commands, "get_entries", side_effect=[[entry(2027, 3, 1, 120)], [entry(2027, 3, 2, 60)]])
    mocker.patch.object(commands.time, "sleep")

    stdout = run_report(config, ["goal", "1m", "--no-notification"])

    assert "Remaining 0:01:00 to your goal" in stdout
    assert "Goal reached" in stdout
