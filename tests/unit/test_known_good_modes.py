"""CHIRP's Mode column gives modulation and bandwidth; TStep is only the tuning step."""
import csv
import io
import json

import pytest

from src.converter.chirp import ChirpGenerator, ChirpParser
from src.converter.logic import convert_format
from src.converter.models import Channel

HEADER = "Location,Name,Frequency,Duplex,Offset,Tone,Mode,TStep,Skip,Power"


@pytest.mark.parametrize("mode, step, modulation, bandwidth", [
    ("FM", "5.00", "FM", 25000),
    ("FM", "12.50", "FM", 25000),
    ("NFM", "5.00", "FM", 12500),
    ("NFM", "25.00", "FM", 12500),
    ("AM", "5.00", "AM", 25000),
    ("NAM", "5.00", "AM", 12500),
])
def test_chirp_mode(mode, step, modulation, bandwidth):
    [channel] = ChirpParser().parse(f"{HEADER}\n1,TEST,146.520000,,0.600000,,{mode},{step},,5.0W")
    assert (channel.rx_modulation, channel.tx_modulation, channel.bandwidth_hz) == (modulation, modulation, bandwidth)
    assert channel.warnings == []


def test_mode_the_radio_cannot_use_is_reported():
    [channel] = ChirpParser().parse(f"{HEADER}\n1,TEST,146.520000,,0.600000,,DMR,5.00,,5.0W")
    assert "DMR" in channel.warnings[0]


@pytest.mark.parametrize("modulation, bandwidth, mode", [
    ("FM", 25000, "FM"), ("FM", 12500, "NFM"), ("AM", 25000, "AM"), ("AM", 12500, "NAM"),
])
def test_chirp_mode_output(modulation, bandwidth, mode):
    output = ChirpGenerator().generate([Channel(
        name="TEST", tx_freq_hz=146_520_000, rx_freq_hz=146_520_000,
        rx_modulation=modulation, tx_modulation=modulation, bandwidth_hz=bandwidth,
    )])
    [row] = csv.DictReader(io.StringIO(output))
    assert (row["Mode"], row["TStep"]) == (mode, "5.00")


@pytest.mark.parametrize("skip, expected", [("S", True), ("", False), ("P", False)])
def test_chirp_skip(skip, expected):
    channels = ChirpParser().parse(f"{HEADER}\n1,TEST,146.520000,,0.600000,,FM,5.00,{skip},5.0W")
    assert channels[0].skip is expected
    [row] = csv.DictReader(io.StringIO(ChirpGenerator().generate(channels)))
    assert row["Skip"] == ("S" if expected else "")


@pytest.mark.parametrize("scan, skip, expected", [
    (None, "", True),
    (None, "S", False),
    (None, "P", True),
    ("", "S", False),
    ("0", "", False),
    ("0", "S", False),
    ("1", "", True),
    ("1", "S", True),
])
def test_scan_comes_from_skip_unless_the_file_has_a_scan_column(scan, skip, expected):
    content = f"{HEADER}\n1,TEST,146.520000,,0.600000,,FM,5.00,{skip},5.0W"
    if scan is not None:
        content = content.replace("Power", "Power,Scan").replace("5.0W", f"5.0W,{scan}")

    btech, _ = convert_format(content, "chirp", "btech")
    [row] = csv.DictReader(io.StringIO(btech))
    assert row["scan(0=OFF/1=ON)"] == str(int(expected))

    clipboard, _ = convert_format(content, "chirp", "clipboard")
    [entry] = json.loads(clipboard[clipboard.index("{"):])["chs"]
    assert entry.get("s", 0) == int(expected)


@pytest.mark.parametrize("scan, skip", [(True, ""), (False, "S")])
def test_scan_is_written_to_chirp_as_skip_and_survives_the_round_trip(scan, skip):
    output = ChirpGenerator().generate(
        [Channel(name="TEST", tx_freq_hz=146_520_000, rx_freq_hz=146_520_000, scan=scan)]
    )
    [row] = csv.DictReader(io.StringIO(output))
    assert (row["Skip"], row["Scan"]) == (skip, str(int(scan)))
    assert ChirpParser().parse(output)[0].scan is scan
    # CHIRP leaves out our Scan column when it saves the file
    without_scan = output.replace(",Scan,", ",Other,")
    assert ChirpParser().parse(without_scan)[0].scan is scan
