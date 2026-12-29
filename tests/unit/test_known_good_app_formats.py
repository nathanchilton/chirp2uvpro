"""UV-Pro CSV and clipboard text, checked against each other.

ham_and_gmrs.csv and example_clipboard_format.txt hold the same 30 channels in the app's two
formats, so each one shows what the other should convert to.
"""
import csv
import io
import json

import pytest

from src.converter.btech import BtechParser
from src.converter.clipboard import ClipboardGenerator, ClipboardParser

CLIPBOARD_PREFIX = "Copy this text and start BTECH UV"


def read(name):
    with open(f"tests/data/{name}") as f:
        return f.read()


@pytest.mark.parametrize("parser, file_name", [
    (BtechParser(), "ham_and_gmrs.csv"),
    (ClipboardParser(), "example_clipboard_format.txt"),
    (BtechParser(), "example_clipboard_format.txt"),
])
def test_both_formats_parse_to_the_exported_values(parser, file_name):
    expected = [
        (
            row["title"], int(row["tx_freq"]), int(row["rx_freq"]),
            # DCS codes are stored as they are, tones as Hz x 100
            *(int(v) if int(v) < 1000 else int(v) / 100 for v in (
                row["tx_sub_audio(CTCSS=freq/DCS=number)"], row["rx_sub_audio(CTCSS=freq/DCS=number)"]
            )),
            row["tx_power(H/M/L)"], int(row["bandwidth(12500/25000)"]),
            row["scan(0=OFF/1=ON)"] == "1", row["sign(0=OFF/1=ON)"] == "1", row["mute(0=OFF/1=ON)"] == "1", "FM",
        )
        for row in csv.DictReader(io.StringIO(read("ham_and_gmrs.csv")))
    ]
    actual = [
        (
            ch.name, ch.tx_freq_hz, ch.rx_freq_hz, ch.tx_sub_audio_hz, ch.rx_sub_audio_hz,
            ch.tx_power, ch.bandwidth_hz, ch.scan, ch.sign, ch.mute, ch.rx_modulation,
        )
        for ch in parser.parse(read(file_name))
    ]
    assert len(expected) == 30
    assert actual == expected


def test_clipboard_output_matches_the_app():
    output = ClipboardGenerator().generate(BtechParser().parse(read("ham_and_gmrs.csv")))
    assert output.startswith(CLIPBOARD_PREFIX)
    expected = json.loads(read("example_clipboard_format.txt")[len(CLIPBOARD_PREFIX):])
    assert json.loads(output[len(CLIPBOARD_PREFIX):]) == expected


@pytest.mark.parametrize("parser", [ClipboardParser(), BtechParser()])
def test_clipboard_entry_without_tf_is_simplex(parser):
    [channel] = parser.parse('{"chs":[{"n":"S","rf":"146.52"}]}')
    assert (channel.tx_freq_hz, channel.rx_freq_hz) == (146_520_000, 146_520_000)


@pytest.mark.parametrize("parser, content", [
    (BtechParser(), "title,tx_freq,rx_freq,tx_sub_audio,rx_sub_audio\nT,146520000,146520000,1000,0"),
    (ClipboardParser(), '{"chs":[{"n":"T","rf":"146.52","ts":1000}]}'),
])
def test_unusable_tone_is_left_out_with_a_warning(parser, content):
    [channel] = parser.parse(content)
    assert channel.tx_sub_audio_hz == 0
    assert "'1000'" in channel.warnings[0]
