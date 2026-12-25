import csv
import json
import io
from typing import List
from .base import BaseParser, BaseGenerator
from .models import Channel
from .utils import (
    format_freq_to_hz, 
    format_sub_audio_to_hz, 
    format_freq_to_mhz, 
    normalize_power,
    format_power_to_btech,
    format_sub_audio_for_app,
    duplex_from_freqs,
    is_true,
    read_csv_rows,
    unusable_tone_warnings
)

# Meaning of the app's channel fields. BTECH doesn't document them: this comes from comparing
# tests/data/example_clipboard_format.txt with tests/data/ham_and_gmrs.csv, which hold the same
# 30 channels. "id" and "p" have only one value there (1 and 0, next to sign=1 and tx_power=H),
# so other values are unconfirmed.
#   n: name       rf, tf: RX and TX in MHz (no tf: simplex)    ts, rs: TX and RX tone or DCS code
#   s: scan       w: 0 is narrow (no w: wide)                  m: mute       id: sign       p: power

def channel_from_share_data(data: dict) -> Channel:
    """Builds a Channel from one entry of the app's "chs" list, or one using our own field names."""
    def first(*keys):
        return next((data[key] for key in keys if data.get(key) not in (None, '')), None)

    rx = float(format_freq_to_hz(first('rx_freq_hz', 'rf', 'd')))
    tx = float(format_freq_to_hz(first('tx_freq_hz', 'tf', 'f')))
    tx_tone = format_sub_audio_to_hz(first('tx_sub_audio_hz', 'ts', 't'))
    rx_tone = format_sub_audio_to_hz(first('rx_sub_audio_hz', 'rs', 'dt'))
    if rx == 0:
        rx, rx_tone = tx, tx_tone
    elif tx == 0:
        # The app leaves tf out for simplex channels
        tx = rx

    power = first('tx_power', 'p')
    mode = first('m')
    modulation = 'AM' if mode == 'AM' else 'FM'
    duplex, offset_hz = duplex_from_freqs(tx, rx)
    return Channel(
        name=str(first('name', 'n') or ''),
        tx_freq_hz=tx,
        rx_freq_hz=rx,
        duplex=duplex,
        offset_hz=offset_hz,
        tx_sub_audio_hz=tx_tone,
        rx_sub_audio_hz=rx_tone,
        scan=str(first('scan', 's')).strip().lower() in ('1', 'true'),
        tx_power='H' if str(power) == '0' else normalize_power(power),
        bandwidth_hz=12500 if str(data.get('w')) == '0' else 25000,
        mute=is_true(mode),
        sign=is_true(data.get('id')),
        rx_modulation=modulation,
        tx_modulation=modulation,
        warnings=unusable_tone_warnings(first('tx_sub_audio_hz', 'ts', 't'), first('rx_sub_audio_hz', 'rs', 'dt')),
    )

def channel_to_share_data(ch: Channel) -> dict:
    """Builds one entry of the app's "chs" list, leaving out what the app leaves out."""
    def mhz(freq_hz):
        whole, decimals = f"{freq_hz / 1_000_000:.6f}".split(".")
        return f"{whole}.{decimals.rstrip('0').ljust(3, '0')}"

    data = {"n": ch.name, "rf": mhz(ch.rx_freq_hz)}
    if ch.tx_freq_hz != ch.rx_freq_hz:
        data["tf"] = mhz(ch.tx_freq_hz)
    if ch.tx_sub_audio_hz:
        data["ts"] = format_sub_audio_for_app(ch.tx_sub_audio_hz)
    if ch.rx_sub_audio_hz:
        data["rs"] = format_sub_audio_for_app(ch.rx_sub_audio_hz)
    if ch.bandwidth_hz <= 12500:
        data["w"] = 0
    if ch.scan:
        data["s"] = 1
    data["id"] = 1 if ch.sign else 0
    data["p"] = 0
    if ch.mute:
        data["m"] = 1
    return data

class ClipboardParser(BaseParser):
    """
    Parser for Clipboard content (JSON or CSV).
    """
    def parse(self, content: str) -> List[Channel]:
        if not content or not content.strip():
            return []
        
        content = content.strip()

        # Try to find the start of JSON content
        json_start = -1
        for char in ['{', '[']:
            idx = content.find(char)
            if idx != -1:
                if json_start == -1 or idx < json_start:
                    json_start = idx
        
        if json_start != -1:
            try:
                json_content = content[json_start:]
                data = json.loads(json_content)
                
                channels_data = []
                if isinstance(data, list):
                    channels_data = data
                elif isinstance(data, dict):
                    channels_data = data.get('chs', [])
                
                channels = []
                for ch in channels_data:
                    if not isinstance(ch, dict):
                        continue
                    
                    channels.append(channel_from_share_data(ch))
                return channels
            except (json.JSONDecodeError, ValueError, KeyError):
                pass

        # If not JSON, try CSV
        try:
            prefix_indicators = ['Copy this text and start BTECH UV', 'Copy this text and start BWE/BTECH JSON', 'BTECH UV']
            for prefix in prefix_indicators:
                if content.startswith(prefix):
                    content = content[len(prefix):]
                    break
            
            rows = read_csv_rows(content)
            if rows and ('rx_freq_hz' in rows[0] or 'tx_freq_hz' in rows[0]):
                return [channel_from_share_data(row) for row in rows]
        except Exception:
            pass
        
        return []

class ClipboardGenerator(BaseGenerator):
    """
    Generator for Clipboard content (JSON).
    """
    def __init__(self, format: str = 'json'):
        self.format = format

    def generate(self, channels: List[Channel]) -> str:
        if self.format == 'json':
            chs = []
            for ch in channels:
                chs.append(channel_to_share_data(ch))
            
            data = {"chs": chs}
            return f'Copy this text and start BTECH UV{json.dumps(data)}'
        
        elif self.format == 'csv':
            # Generate CSV format
            output = io.StringIO()
            writer = csv.writer(output, lineterminator="\n")
            writer.writerow(["name", "tx_freq_hz", "rx_freq_hz", "tx_sub_audio_hz", "rx_sub_audio_hz"])
            for ch in channels:
                writer.writerow([ch.name, format_freq_to_mhz(ch.tx_freq_hz), format_freq_to_mhz(ch.rx_freq_hz), ch.tx_sub_audio_hz, ch.rx_sub_audio_hz])
            return f"Copy this text and start BTECH UV{output.getvalue().strip()}"
        
        return ""

    def check(self, channels: List[Channel]) -> List[str]:
        warnings = []
        if any(ch.tx_dis for ch in channels):
            warnings.append("Clipboard text can't mark a channel receive-only: turn transmit off in the app for those channels.")
        if any(ch.rx_modulation == 'AM' for ch in channels):
            warnings.append("Clipboard text can't carry AM: set the modulation in the app for those channels.")
        if any(format_power_to_btech(ch.tx_power) not in ('H', '') for ch in channels):
            warnings.append("Clipboard text always says high power: set lower levels in the app.")
        return warnings
