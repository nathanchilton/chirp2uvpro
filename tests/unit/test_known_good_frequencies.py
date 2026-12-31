"""Transmit and receive frequencies, checked against known values rather than round trips.

A round trip passes even if the parser and generator both swap TX and RX.
CHIRP semantics: https://chirpmyradio.com/projects/chirp/wiki/MemoryEditorColumns
"""
import csv
import io

import pytest

from src.converter.btech import BTECH_COLUMNS, BtechParser
from src.converter.chirp import ChirpGenerator, ChirpParser
from src.converter.logic import convert, convert_format
from src.converter.models import Channel

CHIRP_HEADER = (
    "Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,DtcsCode,DtcsPolarity,"
    "RxDtcsCode,CrossMode,Mode,TStep,Skip,Power,Comment,URCALL,RPT1CALL,RPT2CALL,DVCODE"
)


def chirp_file(frequency, duplex, offset):
    return (
        f"{CHIRP_HEADER}\n1,TEST,{frequency},{duplex},{offset},,88.5,88.5,023,NN,023,"
        "Tone->Tone,FM,5.00,,5.0W,,,,,"
    )


@pytest.mark.parametrize("frequency, duplex, offset, tx_hz, rx_hz, tx_disabled", [
    # A 2 m repeater transmits on 146.780 and listens on 146.180, so we do the opposite
    ("146.780000", "-", "0.600000", 146_180_000, 146_780_000, False),
    ("147.040000", "+", "0.600000", 147_640_000, 147_040_000, False),
    ("442.300000", "+", "5.000000", 447_300_000, 442_300_000, False),
    # CHIRP keeps an Offset on simplex channels, where it means nothing
    ("146.520000", "", "0.600000", 146_520_000, 146_520_000, False),
    # "split": Offset is the transmit frequency itself
    ("145.800000", "split", "437.800000", 437_800_000, 145_800_000, False),
    ("162.550000", "off", "0.000000", 162_550_000, 162_550_000, True),
])
def test_chirp_duplex(frequency, duplex, offset, tx_hz, rx_hz, tx_disabled):
    [channel] = ChirpParser().parse(chirp_file(frequency, duplex, offset))
    assert (channel.tx_freq_hz, channel.rx_freq_hz) == (tx_hz, rx_hz)
    assert channel.tx_dis is tx_disabled
    assert channel.warnings == []


@pytest.mark.parametrize("duplex, offset", [("split", ""), ("sideways", "0.6")])
def test_chirp_unknown_transmit_frequency_disables_transmit(duplex, offset):
    [channel] = ChirpParser().parse(chirp_file("146.780000", duplex, offset))
    assert channel.tx_dis is True
    assert len(channel.warnings) == 1


@pytest.mark.parametrize("tx_hz, rx_hz, tx_disabled, frequency, duplex, offset", [
    (146_180_000, 146_780_000, False, "146.780000", "-", "0.600000"),
    (467_625_000, 462_625_000, False, "462.625000", "+", "5.000000"),
    (146_520_000, 146_520_000, False, "146.520000", "", "0.000000"),
    (437_800_000, 145_800_000, False, "145.800000", "split", "437.800000"),
    (162_550_000, 162_550_000, True, "162.550000", "off", "0.000000"),
])
def test_chirp_output(tx_hz, rx_hz, tx_disabled, frequency, duplex, offset):
    output = ChirpGenerator().generate(
        [Channel(name="TEST", tx_freq_hz=tx_hz, rx_freq_hz=rx_hz, tx_dis=tx_disabled)]
    )
    [row] = csv.DictReader(io.StringIO(output))
    assert (row["Frequency"], row["Duplex"], row["Offset"]) == (frequency, duplex, offset)


def test_uv_pro_export_to_chirp():
    """N5RCA is the same repeater in the UV-Pro export and in the CHIRP sample."""
    with open("tests/data/ham_and_gmrs.csv") as f:
        output, _ = convert_format(f.read(), "btech", "chirp")
    with open("tests/data/example_chirp_format.csv") as f:
        expected = {row["Name"]: row for row in csv.DictReader(f)}["N5RCA"]
    actual = {row["Name"]: row for row in csv.DictReader(io.StringIO(output))}["N5RCA"]
    for column in ("Frequency", "Duplex", "Offset"):
        assert actual[column] == expected[column]


def test_btech_reference_file_is_a_real_export():
    """Known values, so that the file can't be replaced by this converter's own output unnoticed."""
    with open("tests/data/ham_and_gmrs.csv") as f:
        rows = list(csv.reader(f))
    assert rows[0] == BTECH_COLUMNS
    assert len(rows) == 31
    # A repeater that transmits on 146.780 and listens on 146.180, so the radio does the opposite
    assert rows[1] == ["N5RCA", "146180000", "146780000", "13180", "0", "H", "25000", "1", "0", "0", "1", "0", "0", "0", "0", "0"]


def test_sample_from_old_version_is_reported():
    with open("tests/data/old_version_btech_output.csv") as f:
        channels = {ch.name: ch for ch in BtechParser().parse(f.read())}
    assert "swapped TX and RX" in channels["N5RCA"].warnings[0]
    assert not any("swapped" in warning for warning in channels["2MCALL"].warnings)


def test_file_from_old_version_with_swapped_frequencies_is_reported():
    # What this converter used to write for CHIRP's 146.780, "-", 0.600
    content = "title,tx_freq,rx_freq,duplex,offset\nN5RCA,146.78,146.18,-,0.6"
    [channel] = BtechParser().parse(content)
    assert (channel.tx_freq_hz, channel.rx_freq_hz) == (146_780_000, 146_180_000)
    assert "swapped TX and RX" in channel.warnings[0]


def test_short_rows_do_not_discard_the_file():
    """Rows may leave out trailing empty cells."""
    good = "1,GOOD,146.780000,-,0.600000,FM"
    for rows in ([good, "2,SHORT"], ["2,SHORT", good]):
        content = "\n".join(["Location,Name,Frequency,Duplex,Offset,Mode", *rows])
        result = convert(content, "auto", "btech")
        assert {ch.name: (ch.tx_freq_hz, ch.rx_freq_hz) for ch in result.channels} == {
            "GOOD": (146_180_000, 146_780_000), "SHORT": (0, 0),
        }
        assert "No receive frequency (SHORT)" in result.warning


def test_chirp_offset_below_zero_disables_transmit():
    """An offset typed in kHz would otherwise give a negative transmit frequency."""
    channel = ChirpParser().parse(chirp_file("146.520000", "-", "600"))[0]
    assert channel.tx_dis
    assert channel.tx_freq_hz == channel.rx_freq_hz == 146_520_000
    assert "transmit is disabled" in channel.warnings[0]
