import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "src", "cli", "main.py")
CHIRP = "Location,Name,Frequency,Duplex,Offset,Tone\n1,N5RCA,146.780000,-,0.600000,\n"


@pytest.mark.parametrize("command, folder", [
    (["src/cli/main.py"], ROOT),  # as documented in the README
    (["-m", "src.cli.main"], ROOT),
    ([SCRIPT], None),  # from any other folder
])
def test_convert(command, folder, tmp_path):
    source = tmp_path / "input.csv"
    target = tmp_path / "output.csv"
    source.write_text(CHIRP)
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    subprocess.run(
        [sys.executable, *command, "convert", "--from", "chirp", "--to", "btech",
         "--input", str(source), "--output", str(target)],
        cwd=folder or tmp_path, env=env, check=True,
    )
    assert "N5RCA,146180000,146780000," in target.read_text()


def test_warnings_go_to_stderr_not_into_the_output():
    rows = "".join(f"{i},CH{i},146.520000,,0.000000,\n" for i in range(35))
    result = subprocess.run(
        [sys.executable, SCRIPT, "convert", "--from", "chirp", "--to", "btech"],
        input="Location,Name,Frequency,Duplex,Offset,Tone\n" + rows, capture_output=True, text=True, check=True,
    )
    assert "first 30 of 35 channels" in result.stderr
    assert result.stdout.startswith("title,tx_freq") and len(result.stdout.splitlines()) == 31


@pytest.mark.parametrize("source_format, data", [
    ("chirp", b""),
    ("btech", b'BTECH UV{"chs":[{"n":"T","rf":"146.52"'),
])
def test_failed_conversion_keeps_output(tmp_path, source_format, data):
    target = tmp_path / "existing.csv"
    target.write_bytes(b"keep me\r\n")
    result = subprocess.run(
        [sys.executable, SCRIPT, "convert", "--from", source_format, "--to", "btech",
         "--output", str(target)],
        input=data, capture_output=True,
    )
    assert result.returncode != 0
    assert result.stderr and not result.stdout
    assert target.read_bytes() == b"keep me\r\n"


def test_convert_in_place_reads_windows_1252_before_writing(tmp_path):
    path = tmp_path / "channels.csv"
    path.write_bytes(CHIRP.replace("N5RCA", "Café €").encode("cp1252"))
    subprocess.run(
        [sys.executable, SCRIPT, "convert", "--from", "chirp", "--to", "btech",
         "--input", str(path), "--output", str(path)],
        check=True,
    )
    assert "Café €,146180000,146780000," in path.read_text(encoding="utf-8")


def test_piped_conversion_preserves_names_and_line_endings():
    result = subprocess.run(
        [sys.executable, SCRIPT, "convert", "--from", "chirp", "--to", "chirp"],
        env={**os.environ, "PYTHONIOENCODING": "ascii"},
        input=CHIRP.replace("N5RCA", "Café €").encode("cp1252"), capture_output=True, check=True,
    )
    assert "Café €" in result.stdout.decode("utf-8")
    assert b"\r\r\n" not in result.stdout


@pytest.mark.parametrize("fmt, start", [
    ("json", '{"chs":'),
    ("csv", "name,tx_freq_hz,rx_freq_hz,"),
])
def test_clipboard_format_on_pipes(fmt, start):
    result = subprocess.run(
        [sys.executable, SCRIPT, "convert", "--from", "chirp", "--to", "clipboard",
         "--input", "-", "--output", "-", "--clipboard-format", fmt],
        input=CHIRP, text=True, capture_output=True, check=True,
    )
    assert result.stdout.startswith("Copy this text and start BTECH UV" + start)
    assert "N5RCA" in result.stdout
