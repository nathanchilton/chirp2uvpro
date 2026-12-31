import csv
import math
import pandas as pd
import io
from typing import List
from .base import BaseParser, BaseGenerator, ConversionError
from .chirp import ChirpParser
from .clipboard import channel_from_share_data
from .models import Channel
from .utils import (
    format_freq_to_hz,
    format_sub_audio_to_hz,
    format_power_to_btech,
    normalize_power,
    is_true,
    duplex_from_freqs,
    unusable_tone_warnings,
    format_sub_audio_for_app,
)

class BtechParser(BaseParser):
    def parse(self, content: str) -> List[Channel]:
        if not content:
            return []

        # 1. Try to find the start of JSON content
        json_start = -1
        for char in ['{', '[']:
            idx = content.find(char)
            if idx != -1:
                if json_start == -1 or idx < json_start:
                    json_start = idx
        
        if json_start != -1:
            try:
                import json
                json_content = content[json_start:]
                # Check if it's valid JSON
                json.loads(json_content)
                content = json_content
            except (json.JSONDecodeError, ValueError):
                pass

        # 2. Try to find the start of CSV content
        # Strip known prefixes
        prefixes = ["B1TECH UV", "BWE/BTECH CSV", "BTECH UV"]
        for prefix in prefixes:
            if content.startswith(prefix):
                content = content[len(prefix):].lstrip()
                break

        try:
            if content.startswith('{') or content.startswith('['):
                import json
                data = json.loads(content)
                channels = []
                if isinstance(data, list):
                    # If it's a list of channels directly
                    for ch_data in data:
                        channels.append(channel_from_share_data(ch_data))
                elif isinstance(data, dict):
                    # If it's a dict with 'chs' key
                    for ch_data in data.get('chs', []):
                        channels.append(channel_from_share_data(ch_data))
                return channels
            
            df = pd.read_csv(io.StringIO(content), dtype=str, keep_default_na=False, na_values=['', 'nan'])
            if df.empty:
                return []

            cols = df.columns.tolist()
            if not any('tx_freq' in col.lower() for col in cols):
                # One Frequency column plus Duplex/Offset is CHIRP's layout, whatever the file is called
                return ChirpParser().parse(content)

            def find_col(keywords):
                for kw in keywords:
                    for col in cols:
                        if kw.lower() in col.lower():
                            return col
                return None

            col_map = {
                'name': find_col(['title', 'name', 'channel']),
                'location': find_col(['location', 'loc']),
                'skip': find_col(['skip']),
                'tx_freq': find_col(['tx_freq', 'frequency', 'tx']),
                'rx_freq': find_col(['rx_freq', 'frequency', 'rx']),
                'tx_sub_audio': find_col(['tx_sub_audio', 'ctcss', 'dcs', 'rToneFreq']),
                'rx_sub_audio': find_col(['rx_sub_audio', 'ctcss', 'dcs', 'cToneF', 'cToneFreq']),
                'tx_power': find_col(['tx_power', 'pad', 'power']),
                'bandwidth': find_col(['bandwidth']),

                'scan': find_col(['scan']),
                'talk_around': find_col(['talk_around', 'ta']),
                'pre_de_emph_bypass': find_col(['pre_de_emph_bypass', 'predeemphbypass', 'pre_emphasis']),
                'sign': find_col(['sign']),
                'tx_dis': find_col(['tx_dis', 'txdis', 'transmit_disable']),
                'bclo': find_col(['bclo']),
                'mute': find_col(['mute']),
                'rx_mod': find_col(['rx_modulation', 'rx_mode', 'Mode']),
                'tx_mod': find_col(['tx_modulation', 'tx_mode', 'Mode']),
                'duplex': find_col(['duplex', 'Duplex']),
            }

            channels = []
            for _, row in df.iterrows():
                ch = Channel()
                ch.name = unescape_name(str(row[col_map['name']])) if col_map['name'] and not pd.isna(row[col_map['name']]) else ''
                ch.location = str(row[col_map['location']]) if col_map['location'] and not pd.isna(row[col_map['location']]) else ''
                ch.skip = is_true(row[col_map['skip']]) if col_map['skip'] and not pd.isna(row[col_map['skip']]) else False
                
                tx_f = read_frequency(ch, row, col_map['tx_freq'], "Unreadable TX frequency '{}'")
                rx_f = read_frequency(ch, row, col_map['rx_freq'], "Unreadable RX frequency '{}', so the TX frequency is used")

                rx_missing = rx_f == 0
                if rx_missing:
                    rx_f = tx_f
                ch.tx_freq_hz = float(tx_f)
                ch.rx_freq_hz = float(rx_f)

                # Both frequencies are in the file, so duplex and offset only describe them
                ch.duplex, ch.offset_hz = duplex_from_freqs(ch.tx_freq_hz, ch.rx_freq_hz)
                file_duplex = str(row[col_map['duplex']]).strip() if col_map['duplex'] else ''
                if file_duplex in ('+', '-') and ch.duplex in ('+', '-') and file_duplex != ch.duplex:
                    ch.warnings.append(
                        "Duplex contradicts the TX and RX frequencies. Older versions of this converter "
                        "swapped TX and RX: if it made this file, convert the original again"
                    )

                ch.tx_sub_audio_hz = format_sub_audio_to_hz(row[col_map['tx_sub_audio']]) if col_map['tx_sub_audio'] and not pd.isna(row[col_map['tx_sub_audio']]) else 0.0
                ch.rx_sub_audio_hz = format_sub_audio_to_hz(row[col_map['rx_sub_audio']]) if col_map['rx_sub_audio'] and not pd.isna(row[col_map['rx_sub_audio']]) else 0.0
                if col_map['rx_freq'] and rx_missing:
                    ch.rx_sub_audio_hz = ch.tx_sub_audio_hz
                else:
                    ch.rx_sub_audio_hz = format_sub_audio_to_hz(row[col_map['rx_sub_audio']]) if col_map['rx_sub_audio'] and not pd.isna(row[col_map['rx_sub_audio']]) else 0

                ch.warnings += unusable_tone_warnings(*(
                    row[col_map[key]] for key in ('tx_sub_audio', 'rx_sub_audio') if col_map[key]
                ))

                ch.tx_power = normalize_power(str(row[col_map['tx_power']])) if col_map['tx_power'] and not pd.isna(row[col_map['tx_power']]) else 'M'
                
                ch.bandwidth_hz = int(read_number(ch, row, col_map['bandwidth'], "Unreadable bandwidth '{}', so 25 kHz is used", 25000))
                
                for flag in ['scan', 'talk_around', 'pre_de_emph_bypass', 'sign', 'tx_dis', 'bclo', 'mute']:
                    col = col_map.get(flag)
                    if col and not pd.isna(row[col]):
                        setattr(ch, flag, is_true(row[col]))
                    else:
                        setattr(ch, flag, False)

                rx_mod = str(row[col_map['rx_mod']]) if col_map['rx_mod'] and not pd.isna(row[col_map['rx_mod']]) else 'FM'
                ch.rx_modulation = 'AM' if rx_mod == 'AM' or rx_mod == '1' else 'FM'
                
                tx_mod = str(row[col_map['tx_mod']]) if col_map['tx_mod'] and not pd.isna(row[col_map['tx_mod']]) else 'FM'
                ch.tx_modulation = 'AM' if tx_mod == 'AM' or tx_mod == '1' else 'FM'

                channels.append(ch)
            return channels
        except pd.errors.EmptyDataError:
            return []
        except Exception as e:
            raise ConversionError(
                "This BTECH data can't be read. It may be damaged or incomplete, or a row may have too many values."
            ) from e

def read_number(ch, row, col, warning, default):
    """Reads a cell. If it holds something other than a number, warns and returns the default."""
    if not col or pd.isna(row[col]):
        return default
    try:
        number = float(row[col])
    except ValueError:
        number = math.nan
    if math.isfinite(number):
        return number
    ch.warnings.append(warning.format(row[col]))
    return default

def read_frequency(ch, row, col, warning):
    return format_freq_to_hz(read_number(ch, row, col, warning, 0))

# The UV-Pro holds 30 channels per group
MAX_CHANNELS = 30

# Headers and units match a CSV exported from the UV-Pro app (tests/data/ham_and_gmrs.csv) and
# https://baofengtech.com/your-complete-channel-import-guide-for-gmrs-pro-uv-pro/
# Frequencies are whole Hz. Tones are Hz x 100, and DCS codes are the code itself.
BTECH_COLUMNS = [
    'title', 'tx_freq', 'rx_freq', 'tx_sub_audio(CTCSS=freq/DCS=number)', 'rx_sub_audio(CTCSS=freq/DCS=number)',
    'tx_power(H/M/L)', 'bandwidth(12500/25000)', 'scan(0=OFF/1=ON)', 'talk around(0=OFF/1=ON)',
    'pre_de_emph_bypass(0=OFF/1=ON)', 'sign(0=OFF/1=ON)', 'tx_dis(0=OFF/1=ON)', 'bclo(0=OFF/1=ON)',
    'mute(0=OFF/1=ON)', 'rx_modulation(0=FM/1=AM)', 'tx_modulation(0=FM/1=AM)',
]

FORMULA_PREFIXES = ('=', '+', '-', '@')

def escape_name(name):
    """Stops a spreadsheet from running a channel name as a formula, by adding an apostrophe."""
    name = ' '.join(str(name).split())
    return f"'{name}" if name.startswith(FORMULA_PREFIXES) else name

def unescape_name(name):
    return name[1:] if name.startswith("'") and name[1:].startswith(FORMULA_PREFIXES) else name

class BtechGenerator(BaseGenerator):
    group_size = MAX_CHANNELS

    def generate(self, channels: List[Channel]) -> str:
        if not channels:
            return ""

        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(BTECH_COLUMNS)

        for ch in channels[:MAX_CHANNELS]:
            writer.writerow([
                escape_name(ch.name),
                round(ch.tx_freq_hz),
                round(ch.rx_freq_hz),
                format_sub_audio_for_app(ch.tx_sub_audio_hz),
                format_sub_audio_for_app(ch.rx_sub_audio_hz),
                format_power_to_btech(ch.tx_power),
                12500 if ch.bandwidth_hz <= 12500 else 25000,
                int(ch.scan),
                int(ch.talk_around),
                int(ch.pre_de_emph_bypass),
                int(ch.sign),
                int(ch.tx_dis),
                int(ch.bclo),
                int(ch.mute),
                int(ch.rx_modulation == 'AM'),
                int(ch.tx_modulation == 'AM'),
            ])

        return output.getvalue().strip()

    def check(self, channels: List[Channel]) -> List[str]:
        warnings = []
        if len(channels) > MAX_CHANNELS:
            warnings.append(
                f"The UV-Pro holds {MAX_CHANNELS} channels per group, so only the first {MAX_CHANNELS} "
                f"of {len(channels)} channels were converted."
            )
        if any(ch.name.startswith(FORMULA_PREFIXES) for ch in channels[:MAX_CHANNELS]):
            warnings.append(
                "Names starting with =, +, - or @ got a leading apostrophe, so that spreadsheets don't run them as formulas."
            )
        return warnings
