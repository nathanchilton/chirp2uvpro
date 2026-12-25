import csv
import io
import pandas as pd

def read_csv_rows(content):
    """Reads CSV text into dicts of stripped strings, keyed by lower-case header.

    Everything stays text, so a channel named "007" or "NA" keeps its name.
    CHIRP allows comment lines starting with "#" and may write a BOM.
    """
    lines = [line for line in content.lstrip('\ufeff').splitlines(keepends=True)
             if line.strip() and not line.startswith('#')]
    reader = csv.reader(io.StringIO(''.join(lines), newline=''))
    header = [name.strip().lower() for name in next(reader, [])]
    return [dict(zip(header, (value.strip() for value in row))) for row in reader]

def is_true(val):
    """Checks if a value represents True."""
    try:
        return float(val) == 1.0
    except (ValueError, TypeError):
        return str(val).strip() == '1'

def format_number_to_str(val):
    """Converts a number to a string, removing .0 if it is an integer."""
    try:
        f = float(val)
        if f.is_integer():
            return f"{int(f)}"
        else:
            return f"{f}"
    except (ValueError, TypeError):
        return str(val)

def format_freq_to_hz(freq_val):
    """Converts frequency to Hz. If value < 3000, assumes MHz. If < 3000000, assumes kHz. Otherwise assumes Hz."""
    try:
        if pd.isna(freq_val):
            return 0
        f = float(freq_val)
        if f < 3000: # Assumes MHz
            return round(f * 1_000_000, 3)
        elif f < 3000000: # Assumes kHz
            return round(f * 1000, 3)
        else: # Assumes Hz
            return round(f, 3)
    except (ValueError, TypeError):
        return 0

# CHIRP writes a transmit/receive pair further apart than this as "split"
# (chirp_common.split_to_offset does the same).
MAX_OFFSET_HZ = 70_000_000

def tx_freq_from_duplex(rx_hz, duplex, offset_hz):
    """Works out the transmit frequency from CHIRP's Frequency, Duplex and Offset.

    CHIRP's Frequency is the receive frequency. Offset is the distance to the
    transmit frequency, except for "split", where it is the transmit frequency.
    """
    if duplex == '+':
        return rx_hz + offset_hz
    if duplex == '-':
        return rx_hz - offset_hz
    if duplex == 'split':
        return offset_hz
    return rx_hz

def duplex_from_freqs(tx_hz, rx_hz):
    """Returns the CHIRP (duplex, offset in Hz) that describes a TX/RX pair."""
    shift = tx_hz - rx_hz
    if shift == 0:
        return 'none', 0.0
    if abs(shift) > MAX_OFFSET_HZ:
        return 'split', tx_hz
    return ('+' if shift > 0 else '-'), abs(shift)

def format_sub_audio_to_hz(sub_audio_val):
    """Converts sub-audio frequency to Hz. Assumes kHz if < 3.0, else Hz."""
    try:
        if pd.isna(sub_audio_val):
            return 0.0
        f = float(sub_audio_val)
        if f < 3.0: # Assumes kHz
            f = f * 1000
        
        # Now f is in Hz.
        # Valid if:
        # 1. It's an integer (DCS code)
        # 2. It's in the CTCSS range (e.g., 60-300 Hz)
        
        is_ctcss = 60 <= f <= 300
        is_dcs = f.is_integer()
        
        if is_ctcss or is_dcs:
            return f
        else:
            return 0.0
    except (ValueError, TypeError):
        return 0.0

def format_freq_to_mhz(freq_val):
    """Converts frequency to MHz."""
    try:
        if pd.isna(freq_val):
            return 0.0
        f = float(freq_val)
        f /= 1_000_000
        return f
    except (ValueError, TypeError):
        return 0.0

def format_sub_audio_to_mhz(sub_audio_val):
    """Converts sub-audio frequency to MHz."""
    try:
        if pd.isna(sub_audio_val):
            return 0.0
        v = float(sub_audio_val)
        v /= 1_000_000
        return v
    except (ValueError, TypeError):
        return 0.0

def normalize_power(p_str):
    """Normalizes power string to 'H', 'M', or 'L'."""
    if pd.isna(p_str) or str(p_str).lower() == 'nan':
        return 'M'
    p_str = str(p_str).upper()
    if p_str in ['H', '4.0W']:
        return 'H'
    if p_str in ['M', '2.5W']:
        return 'M'
    if p_str in ['L', '1.0W']:
        return 'L'
    return p_str

def format_power_to_btech(p_str):
    """Converts power string (H, M, L, 4.0W, etc.) to Btech format (H, M, L)."""
    if pd.isna(p_str) or str(p_str).lower() == 'nan' or str(p_str).strip() == '':
        return ''
    p_str = str(p_str).upper()
    p_map = {"H": "H", "M": "M", "L": "L", "4.0W": "H", "2.5W": "M", "1.0W": "L"}
    return p_map.get(p_str, p_str)

def format_power_to_chirp(p_str):
    """Converts power string (H, M, L, 4.0W, etc.) to Chirp format (4.0W, 2.5W, 1.0W)."""
    if pd.isna(p_str) or str(p_str).lower() == 'nan' or str(p_str).strip() == '':
        return ''
    p_str = str(p_str).upper()
    p_map = {"H": "4.0W", "M": "2.5W", "L": "1.0W", "4.0W": "4.0W", "2.5W": "2.5W", "1.0W": "1.0W"}
    return p_map.get(p_str, p_str)
