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
