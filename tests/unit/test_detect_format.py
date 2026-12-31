import pytest

from src.converter.logic import ConversionError, convert_format, detect_format


@pytest.mark.parametrize("file_name, expected", [
    ("example_chirp_format.csv", "chirp"),
    ("US CA Railroad Channels.csv", "chirp"),
    ("test_upload.csv", "chirp"),
    ("ham_and_gmrs.csv", "btech"),
    ("old_version_btech_output.csv", "btech"),
    ("example_clipboard_format.txt", "clipboard"),
])
def test_sample_files(file_name, expected):
    with open(f"tests/data/{file_name}") as f:
        assert detect_format(f.read()) == expected


@pytest.mark.parametrize("content, expected", [
    ("BTECH UVtitle,tx_freq,rx_freq\nT,146520000,146520000", "btech"),
    ("Copy this text and start BTECH UVname,tx_freq_hz,rx_freq_hz\nT,146.52,146.52", "clipboard"),
    ("\ufeffLocation,Name,Frequency\n1,T,146.52", "chirp"),
    ("column1,column2\nvalue1,value2", "auto"),
    ("", "auto"),
])
def test_other_content(content, expected):
    assert detect_format(content) == expected


def test_auto_detected_btech_keeps_its_settings():
    content = "title,tx_freq,rx_freq,tx_power(H/M/L)\nT,146520000,146520000,H"
    output, _ = convert_format(content, "auto", "btech")
    assert output == convert_format(content, "btech", "btech")[0]
    assert ",H," in output


def test_unrecognised_content_is_an_error():
    with pytest.raises(ConversionError, match="recognise"):
        convert_format("column1,column2\nvalue1,value2", "auto", "btech")
