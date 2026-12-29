import csv
import io

import pytest

from src.converter.btech import BTECH_COLUMNS, BtechGenerator, BtechParser
from src.converter.logic import convert_format
from src.converter.models import Channel
from src.converter.utils import format_power_to_btech, format_power_to_chirp


def test_output_is_identical_to_a_file_exported_by_the_app():
    with open("tests/data/ham_and_gmrs.csv") as f:
        exported = f.read()
    output, warning = convert_format(exported, "btech", "btech")
    assert output.splitlines() == exported.splitlines()
    assert warning is None


def test_chirp_repeater_matches_the_app_export():
    """N5RCA is in both the CHIRP sample and the app export. Sign and scan aren't in CHIRP files."""
    with open("tests/data/example_chirp_format.csv") as f:
        output, _ = convert_format(f.read(), "chirp", "btech")
    with open("tests/data/ham_and_gmrs.csv") as f:
        expected = next(row for row in csv.DictReader(f) if row["title"] == "N5RCA")
    actual = next(row for row in csv.DictReader(io.StringIO(output)) if row["title"] == "N5RCA")
    for column in BTECH_COLUMNS:
        if not column.startswith(("sign", "scan")):
            assert actual[column] == expected[column], column


def simplex(name):
    return Channel(name=name, tx_freq_hz=146_520_000, rx_freq_hz=146_520_000)


def test_channels_over_the_limit_are_reported():
    channels = [simplex(f"CH{i}") for i in range(35)]
    generator = BtechGenerator()
    assert len(generator.generate(channels).splitlines()) == 31
    assert "first 30 of 35 channels" in generator.check(channels)[0]
    assert generator.check(channels[:30]) == []


@pytest.mark.parametrize("name", ["A,B", 'Say "hi"', "=1+1", "+CALL", "-CALL", "@CALL", "'quoted", "007", "NA"])
def test_names_survive_and_keep_columns_aligned(name):
    output = BtechGenerator().generate([simplex(name)])
    [row] = csv.DictReader(io.StringIO(output))
    assert row["tx_freq"] == "146520000"
    assert not row["title"].startswith(("=", "+", "-", "@"))
    assert BtechParser().parse(output)[0].name == name


@pytest.mark.parametrize("power, level", [
    ("50W", "H"), ("5.0W", "H"), ("4.0W", "H"), ("3.0W", "M"), ("2.5W", "M"), ("1.0W", "L"), ("0.5W", "L"),
    ("H", "H"), ("m", "M"), ("L", "L"), ("", "M"), ("high-ish", "M"),
])
def test_power_levels(power, level):
    assert format_power_to_btech(power) == level


@pytest.mark.parametrize("power, watts", [("H", "4.0W"), ("M", "2.5W"), ("L", "1.0W"), ("5.0W", "5.0W"), ("50", "50.0W")])
def test_chirp_power(power, watts):
    assert format_power_to_chirp(power) == watts
