from .models import Channel
from .utils import is_dcs_code, normalize_power


def channel_problems(ch: Channel) -> list[str]:
    """Returns what is wrong with a channel, whatever format it is converted to."""
    # TX and RX can have the same problem
    problems = list(dict.fromkeys(ch.warnings))
    if ch.rx_freq_hz <= 0:
        problems.append("No receive frequency")
    elif ch.tx_freq_hz <= 0 and not ch.tx_dis:
        problems.append("No transmit frequency")
    return problems


def preview_rows(channels: list[Channel], groups: list[list[int]]) -> list[dict]:
    """
    Describes channels for people to check before they download them.

    groups has the channel numbers in each group, counting from 1.
    """
    group_of = {number: index for index, numbers in enumerate(groups, start=1) for number in numbers}
    rows = []
    for number, ch in enumerate(channels, start=1):
        rows.append({
            'number': number,
            'group': group_of.get(number),
            'name': ch.name,
            'rx': _mhz(ch.rx_freq_hz),
            'tx': 'Off' if ch.tx_dis else _mhz(ch.tx_freq_hz),
            'rx_tone': _tone(ch.rx_sub_audio_hz),
            'tx_tone': _tone(ch.tx_sub_audio_hz),
            'mode': ch.rx_modulation,
            'bandwidth': f"{ch.bandwidth_hz / 1000:g} kHz",
            'power': {'H': 'High', 'M': 'Medium', 'L': 'Low'}[normalize_power(ch.tx_power)],
            'problems': channel_problems(ch),
        })
    return rows


def _mhz(freq_hz):
    return f"{freq_hz / 1_000_000:.4f}" if freq_hz % 100 == 0 else f"{freq_hz / 1_000_000:.6f}"


def _tone(value):
    if not value:
        return ''
    return f"DCS {int(value):03d}" if is_dcs_code(value) else f"{value:.1f} Hz"
