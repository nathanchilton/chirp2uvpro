from src.converter.logic import convert
from src.converter.models import Channel
from src.converter.preview import preview_rows


def test_known_channels():
    content = (
        "Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,DtcsCode,Mode,Power\n"
        "1,N5RCA,146.780000,-,0.600000,Tone,131.8,88.5,023,FM,5.0W\n"
        "2,NOAA,162.550000,off,0.000000,,88.5,88.5,023,NFM,1.0W\n"
        "3,DCS,462.562500,,0.000000,DTCS,88.5,88.5,047,FM,2.5W\n"
    )
    result = convert(content, "chirp", "btech")
    columns = ("name", "rx", "tx", "rx_tone", "tx_tone", "mode", "bandwidth", "power", "problems")
    assert [tuple(row[c] for c in columns) for row in preview_rows(result.channels, "btech")] == [
        ("N5RCA", "146.7800", "146.1800", "", "131.8 Hz", "FM", "25 kHz", "High", []),
        ("NOAA", "162.5500", "Off", "", "", "FM", "12.5 kHz", "Low", []),
        ("DCS", "462.5625", "462.5625", "DCS 047", "DCS 047", "FM", "25 kHz", "Medium", []),
    ]


def test_suspicious_rows_are_flagged():
    content = "Location,Name,Frequency,Mode\n1,EMPTY,,FM\n2,DIGITAL,440.000000,DMR\n3,GOOD,146.520000,FM\n"
    result = convert(content, "chirp", "btech")
    empty, digital, good = preview_rows(result.channels, "btech")
    assert empty["problems"] == ["No receive frequency"]
    assert "DMR" in digital["problems"][0]
    assert good["problems"] == []
    assert "No receive frequency (EMPTY)" in result.warning


def test_channels_over_the_limit_are_flagged_only_where_it_applies():
    channels = [Channel(name=str(i), tx_freq_hz=146_520_000, rx_freq_hz=146_520_000) for i in range(31)]
    flagged = [row["number"] for row in preview_rows(channels, "btech") if row["problems"]]
    assert flagged == [31]
    assert not any(row["problems"] for row in preview_rows(channels, "chirp"))


def test_missing_transmit_frequency_is_flagged():
    content = "title,tx_freq,rx_freq,tx_dis\nBAD,0,146520000,0\nRXONLY,0,146520000,1\n"
    result = convert(content, "btech", "chirp")
    assert [row["problems"] for row in preview_rows(result.channels, "chirp")] == [["No transmit frequency"], []]
    assert result.warning == "No transmit frequency (BAD)."


def test_a_problem_with_both_tones_is_listed_once():
    content = "title,tx_freq,rx_freq,tx_sub_audio,rx_sub_audio\nA,146520000,146520000,999,999\n"
    result = convert(content, "btech", "chirp")
    assert result.warning == "Unusable tone or DCS code '999' was left out (A)."
