"""UV-Pro settings that CHIRP has no place for: they survive a round trip, and give a warning."""
import csv
import io

import pytest

from src.converter.btech import BTECH_COLUMNS
from src.converter.chirp import ChirpParser
from src.converter.logic import convert_format


def btech_file(tx=146_180_000, rx=146_780_000, tx_dis=0, rx_mod=0, tx_mod=0):
    return ",".join(BTECH_COLUMNS) + f"\nTEST,{tx},{rx},13180,0,H,25000,1,0,0,1,{tx_dis},0,0,{rx_mod},{tx_mod}"


@pytest.mark.parametrize("settings, columns, warned", [
    ({"tx_dis": 1}, {"Duplex": "off", "TxFrequency": "146.180000", "TxMode": ""}, ["TxFrequency"]),
    ({"rx_mod": 1}, {"Mode": "AM", "TxFrequency": "", "TxMode": "FM"}, ["TxMode"]),
    ({"tx_mod": 1}, {"Mode": "FM", "TxFrequency": "", "TxMode": "AM"}, ["TxMode"]),
    ({"tx_dis": 1, "rx_mod": 1}, {"TxFrequency": "146.180000", "TxMode": "FM"}, ["TxFrequency", "TxMode"]),
    # Nothing is lost here
    ({}, {"Duplex": "-", "TxFrequency": "", "TxMode": ""}, []),
    ({"tx_dis": 1, "tx": 146_780_000}, {"Duplex": "off", "TxFrequency": "", "TxMode": ""}, []),
    ({"rx_mod": 1, "tx_mod": 1}, {"Mode": "AM", "TxFrequency": "", "TxMode": ""}, []),
])
def test_btech_to_chirp_and_back(settings, columns, warned):
    original = btech_file(**settings)
    chirp, warning = convert_format(original, "btech", "chirp")
    [row] = csv.DictReader(io.StringIO(chirp))
    assert {column: row[column] for column in columns} == columns
    lines = (warning or "").splitlines()
    assert len(lines) == len(warned) and all(column in line for column, line in zip(warned, lines))

    assert convert_format(chirp, "auto", "btech") == (original, None)


@pytest.mark.parametrize("duplex, tx_hz", [("", 146_780_000), ("+", 147_380_000)])
def test_tx_frequency_only_applies_while_transmit_is_off(duplex, tx_hz):
    """Someone may turn transmit on again in a spreadsheet."""
    [channel] = ChirpParser().parse(
        f"Location,Name,Frequency,Duplex,Offset,TxFrequency\n1,T,146.780000,{duplex},0.600000,146.180000"
    )
    assert channel.tx_freq_hz == tx_hz
