"""BTECH values that can't be read must not make a channel, or the whole file, disappear unnoticed."""
import subprocess
import sys

import pytest

from src.converter.btech import BtechParser
from src.converter.logic import ConversionError, convert
from tests.conftest import ROOT

HEADER = "title,tx_freq,rx_freq,tx_sub_audio,rx_sub_audio,bandwidth"
GOOD = "GOOD,146180000,146780000,13180,0,12500"


@pytest.mark.parametrize("value", ["25K", "wide", "inf", "NaN"])
def test_unreadable_bandwidth_keeps_the_channel(value):
    result = convert(f"{HEADER}\n{GOOD}\nBAD,147640000,147040000,0,0,{value}", "btech", "btech")
    assert [(ch.name, ch.tx_freq_hz, ch.rx_freq_hz, ch.bandwidth_hz) for ch in result.channels] == [
        ("GOOD", 146_180_000, 146_780_000, 12500), ("BAD", 147_640_000, 147_040_000, 25000),
    ]
    assert result.warning == f"Unreadable bandwidth '{value}', so 25 kHz is used (BAD)."
    assert "BAD,147640000,147040000," in result.output


@pytest.mark.parametrize("tx, rx, expected, warning", [
    ("146180000", "abc", (146_180_000, 146_180_000), "Unreadable RX frequency 'abc'"),
    ("abc", "146780000", (0, 146_780_000), "Unreadable TX frequency 'abc'"),
    ("inf", "146780000", (0, 146_780_000), "Unreadable TX frequency 'inf'"),
])
def test_unreadable_frequency_keeps_the_channel(tx, rx, expected, warning):
    result = convert(f"{HEADER}\nBAD,{tx},{rx},0,0,25000\n{GOOD}", "btech", "btech")
    assert (result.channels[0].tx_freq_hz, result.channels[0].rx_freq_hz) == expected
    assert result.channels[1].warnings == []
    assert warning in result.warning


def test_empty_values_give_no_warning():
    [channel] = BtechParser().parse(f"{HEADER}\nT,146520000,,,,")
    assert (channel.rx_freq_hz, channel.bandwidth_hz, channel.warnings) == (146_520_000, 25000, [])


@pytest.mark.parametrize("content", [
    f"{HEADER}\n{GOOD}\n{GOOD},1,2,3",
    'BTECH UV{"chs":[{"n":"T","rf":"146.52"',
])
def test_unreadable_data_is_an_error(content):
    with pytest.raises(ConversionError, match="BTECH data can't be read"):
        BtechParser().parse(content)


def test_cli_output_contains_only_the_converted_data():
    result = subprocess.run(
        [sys.executable, "src/cli/main.py", "convert", "--from", "btech", "--to", "btech"],
        input=f"{HEADER}\n{GOOD}\nBAD,147640000,147040000,0,0,25K\n",
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert [line.split(",")[0] for line in result.stdout.splitlines()] == ["title", "GOOD", "BAD"]
    assert "25K" in result.stderr
