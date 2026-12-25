"""One test per CHIRP tone mode, checked against known values.

Which column applies in each mode comes from split_tone_encode() in CHIRP's chirp_common.py and
https://chirpmyradio.com/projects/chirp/wiki/MemoryEditorColumns
"""
import csv
import io

import pytest

from src.converter.chirp import ChirpGenerator, ChirpParser
from src.converter.logic import convert_format
from src.converter.models import Channel

HEADER = (
    "Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,DtcsCode,DtcsPolarity,"
    "RxDtcsCode,CrossMode,Mode,TStep,Skip,Power,Comment,URCALL,RPT1CALL,RPT2CALL,DVCODE"
)


def parse(tone, cross="Tone->Tone", rtone="100.0", ctone="131.8", polarity="NN"):
    [channel] = ChirpParser().parse(
        f"{HEADER}\n1,TEST,146.520000,,0.600000,{tone},{rtone},{ctone},047,{polarity},205,{cross},FM,5.00,,5.0W,,,,,"
    )
    return channel


@pytest.mark.parametrize("tone, cross, tx, rx", [
    ("", "Tone->Tone", 0, 0),
    ("Tone", "Tone->Tone", 100.0, 0),
    ("TSQL", "Tone->Tone", 131.8, 131.8),
    ("DTCS", "Tone->Tone", 47, 47),
    ("Cross", "Tone->Tone", 100.0, 131.8),
    ("Cross", "Tone->DTCS", 100.0, 205),
    ("Cross", "DTCS->Tone", 47, 131.8),
    ("Cross", "DTCS->DTCS", 47, 205),
    ("Cross", "Tone->", 100.0, 0),
    ("Cross", "DTCS->", 47, 0),
    ("Cross", "->Tone", 0, 131.8),
    ("Cross", "->DTCS", 0, 205),
])
def test_chirp_tone_modes(tone, cross, tx, rx):
    channel = parse(tone, cross)
    assert (channel.tx_sub_audio_hz, channel.rx_sub_audio_hz) == (tx, rx)
    assert channel.warnings == []


@pytest.mark.parametrize("tone", ["TSQL-R", "DTCS-R"])
def test_reverse_squelch_sets_no_tones_and_warns(tone):
    channel = parse(tone)
    assert (channel.tx_sub_audio_hz, channel.rx_sub_audio_hz) == (0, 0)
    assert tone in channel.warnings[0]


@pytest.mark.parametrize("tone, cross, polarity, warned", [
    ("DTCS", "Tone->Tone", "NR", True),
    ("DTCS", "Tone->Tone", "NN", False),
    ("Cross", "DTCS->Tone", "NR", False),
    ("Tone", "Tone->Tone", "RR", False),
])
def test_reversed_dcs_polarity_warns_only_where_a_code_is_used(tone, cross, polarity, warned):
    assert bool(parse(tone, cross, polarity=polarity).warnings) is warned


def test_tone_that_looks_like_a_dcs_code_is_not_turned_into_one():
    channel = parse("Tone", rtone="114.0")
    assert channel.tx_sub_audio_hz == 0
    assert "114.0" in channel.warnings[0]


@pytest.mark.parametrize("tx, rx, expected", [
    (0, 0, {"Tone": ""}),
    (100.0, 0, {"Tone": "Tone", "rToneFreq": "100.0"}),
    (131.8, 131.8, {"Tone": "TSQL", "cToneFreq": "131.8"}),
    (47, 47, {"Tone": "DTCS", "DtcsCode": "047"}),
    (100.0, 131.8, {"Tone": "Cross", "CrossMode": "Tone->Tone", "rToneFreq": "100.0", "cToneFreq": "131.8"}),
    (47, 0, {"Tone": "Cross", "CrossMode": "DTCS->", "DtcsCode": "047"}),
    (0, 205, {"Tone": "Cross", "CrossMode": "->DTCS", "RxDtcsCode": "205"}),
    (47, 131.8, {"Tone": "Cross", "CrossMode": "DTCS->Tone", "DtcsCode": "047", "cToneFreq": "131.8"}),
])
def test_chirp_tone_output(tx, rx, expected):
    output = ChirpGenerator().generate([Channel(
        name="TEST", tx_freq_hz=146_520_000, rx_freq_hz=146_520_000, tx_sub_audio_hz=tx, rx_sub_audio_hz=rx
    )])
    [row] = csv.DictReader(io.StringIO(output))
    assert {column: row[column] for column in expected} == expected


def test_warnings_reach_the_user():
    content = f"{HEADER}\n20,NU5G,442.300000,+,5.000000,TSQL-R,88.5,88.5,047,NN,023,Tone->Tone,FM,5.00,,5.0W,,,,,"
    _, warning = convert_format(content, "chirp", "btech")
    assert "TSQL-R" in warning and "NU5G" in warning
