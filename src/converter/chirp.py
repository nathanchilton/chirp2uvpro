import pandas as pd
import io
from typing import List
from .base import BaseParser, BaseGenerator
from .models import Channel
from .utils import (
    format_freq_to_hz,
    format_sub_audio_to_hz,
    format_power_to_btech,
    format_power_to_chirp,
    normalize_power,
    is_true,
    read_csv_rows,
    is_dcs_code,
    tx_freq_from_duplex,
    duplex_from_freqs
)

# Modes the UV-Pro can use, as (modulation, bandwidth in Hz)
CHIRP_MODES = {
    '': ('FM', 25000),
    'F': ('FM', 25000),
    'FM': ('FM', 25000),
    'NFM': ('FM', 12500),
    'AM': ('AM', 25000),
    'NAM': ('AM', 12500),
}

class ChirpParser(BaseParser):
    def parse(self, content: str) -> List[Channel]:
        if not content:
            return []
        
        # Strip known prefixes
        prefixes = ["BWE/BCR JSON", "BWE/BTECH CSV", "B1TECH UV", "BTECH UV"]
        for prefix in prefixes:
            if content.startswith(prefix):
                content = content[len(prefix):].lstrip()
                break
        
        channels = []
        for row in read_csv_rows(content):
            # Without a Frequency column this isn't a CHIRP file
            if 'frequency' not in row:
                return []

            ch = Channel()
            ch.name = row.get('name', '')
            ch.location = row.get('location', '')
            self._parse_frequencies(ch, row)

            self._parse_mode(ch, row)
            self._parse_tones(ch, row)

            ch.tx_power = row.get('power') or 'M'
            # CHIRP writes "S" for skip. Older versions of this converter wrote "1".
            ch.skip = row.get('skip', '').upper() == 'S' or is_true(row.get('skip', ''))

            # CHIRP has only Skip. ChirpGenerator adds Scan, which then decides.
            scan = row.get('scan', '')
            ch.scan = is_true(scan) if scan else not ch.skip

            # Flags aren't part of CHIRP's format. ChirpGenerator adds them (as "TalkAround").
            for flag in ['talk_around', 'pre_de_emph_bypass', 'sign', 'tx_dis', 'bclo', 'mute']:
                value = row.get(flag.replace('_', ''), row.get(flag, ''))
                if is_true(value):
                    setattr(ch, flag, True)

            channels.append(ch)

        return channels

    def _parse_frequencies(self, ch, row):
        """Frequency is the receive frequency; Duplex and Offset say where to transmit."""
        ch.rx_freq_hz = float(format_freq_to_hz(row.get('frequency')))
        duplex = row.get('duplex', '').lower()
        offset_hz = float(format_freq_to_hz(row.get('offset')))

        if duplex in ('', '0', 'none'):
            duplex = ''
        elif duplex == 'off':
            ch.tx_dis = True
        elif duplex == '+' or (duplex == '-' and not 0 < ch.rx_freq_hz <= offset_hz):
            if offset_hz == 0:
                ch.warnings.append(f"Duplex is '{duplex}' but there is no Offset, so the channel is simplex")
        elif duplex != 'split' or offset_hz == 0:
            ch.warnings.append(f"Can't tell where to transmit (Duplex '{duplex}'), so transmit is disabled")
            ch.tx_dis = True
            duplex = ''

        ch.tx_freq_hz = tx_freq_from_duplex(ch.rx_freq_hz, duplex, offset_hz)
        if duplex == 'off':
            # Our own column, for what "off" has no place for
            ch.tx_freq_hz = float(format_freq_to_hz(row.get('txfrequency'))) or ch.rx_freq_hz
        ch.duplex, ch.offset_hz = duplex_from_freqs(ch.tx_freq_hz, ch.rx_freq_hz)

    def _parse_mode(self, ch, row):
        """Mode gives both modulation and bandwidth. TStep is only the tuning step."""
        mode = row.get('mode', '').upper()
        if mode not in CHIRP_MODES:
            ch.warnings.append(f"Mode '{mode}' isn't supported, so the channel is set to FM")
        ch.rx_modulation, ch.bandwidth_hz = CHIRP_MODES.get(mode, ('FM', 25000))
        # Our own column, only filled in if transmit differs
        tx_mode = row.get('txmode', '').upper()
        ch.tx_modulation = tx_mode if tx_mode in ('FM', 'AM') else ch.rx_modulation

    def _parse_tones(self, ch, row):
        """Tone says which of the tone and code columns apply; the rest hold unused defaults.

        This follows split_tone_encode() in CHIRP's chirp_common.py.
        """
        mode = row.get('tone', '').lower()
        # A file with only one of the two tone columns uses it for both, as CHIRP does.
        # Older versions of this converter wrote cToneFreq as "cToneF".
        ctone = row.get('ctonefreq', row.get('ctonef', row.get('rtonefreq')))
        rtone = row.get('rtonefreq', ctone)
        dtcs = row.get('dtcscode')

        if mode in ('', 'none'):
            return
        if mode == 'tone':
            tx, rx = ('tone', rtone), None
        elif mode == 'tsql':
            tx = rx = ('tone', ctone)
        elif mode == 'dtcs':
            tx = rx = ('dtcs', dtcs)
        elif mode == 'cross' and '->' in row.get('crossmode', ''):
            tx_kind, rx_kind = row['crossmode'].lower().split('->', 1)
            tx = {'tone': ('tone', rtone), 'dtcs': ('dtcs', dtcs)}.get(tx_kind)
            rx = {'tone': ('tone', ctone), 'dtcs': ('dtcs', row.get('rxdtcscode', dtcs))}.get(rx_kind)
        else:
            # Includes TSQL-R and DTCS-R, which mute the receiver when the tone is present
            ch.warnings.append(f"Tone mode '{row['tone']}' isn't supported, so no tones are set")
            return

        ch.tx_sub_audio_hz = self._tone_value(ch, tx)
        ch.rx_sub_audio_hz = self._tone_value(ch, rx)

        polarity = row.get('dtcspolarity', '').upper().ljust(2, 'N')
        if (tx and tx[0] == 'dtcs' and polarity[0] == 'R') or (rx and rx[0] == 'dtcs' and polarity[1] == 'R'):
            ch.warnings.append("Reversed DCS polarity can't be carried over, so the normal code is used")

    def _tone_value(self, ch, tone):
        if tone is None:
            return 0.0
        kind, text = tone
        value = float(format_sub_audio_to_hz(text))
        # Tones and DCS codes share a field, so a tone that looks like a code can't be stored
        if value == 0 or is_dcs_code(value) != (kind == 'dtcs'):
            ch.warnings.append(f"Unusable {'DCS code' if kind == 'dtcs' else 'tone'} '{text or ''}' was left out")
            return 0.0
        return value

class ChirpGenerator(BaseGenerator):
    def generate(self, channels: List[Channel]) -> str:
        if not channels:
            return ""
            
        # CHIRP rejects rows without a whole-number Location, and UV-Pro files have none
        locations = [ch.location for ch in channels]
        if not all(loc.isdecimal() for loc in locations) or len(set(locations)) < len(locations):
            locations = range(1, len(channels) + 1)

        rows = []
        for ch, location in zip(channels, locations):
            ch_row = {}
            ch_rel_name = ch.name
            ch_row['Name'] = ch_rel_name
            ch_row['Location'] = location
            
            # Frequency is the receive frequency; Duplex and Offset say where to transmit
            ch_row['Frequency'] = f'{ch.rx_freq_hz / 1_000_000:.6f}'
            duplex, offset_hz = duplex_from_freqs(ch.tx_freq_hz, ch.rx_freq_hz)
            if ch.tx_dis:
                duplex, offset_hz = 'off', 0.0
            ch_row['Duplex'] = '' if duplex == 'none' else duplex
            ch_row['Offset'] = f'{offset_hz / 1_000_000:.6f}'

            ch_row.update(self._tone_columns(ch.tx_sub_audio_hz, ch.rx_sub_audio_hz))

            ch_row['Mode'] = ('N' if ch.bandwidth_hz <= 12500 else '') + ch.rx_modulation
            ch_row['TStep'] = '5.00'
            ch_row['Power'] = format_power_to_chirp(ch.tx_power)
            
            ch_row.update({
                 # CHIRP doesn't use our Scan column, so Skip has to say it too
                 'Skip': 'S' if ch.skip or not ch.scan else '',
                 'Scan': '1' if ch.scan else '0',
                 'TalkAround': '1' if ch.talk_around else '0',
                 'Mute': '1' if ch.mute else '0',
                 'Sign': '1' if ch.sign else '0',
                 'TxDis': '1' if ch.tx_dis else '0',
                 'Bclo': '1' if ch.bclo else '0',
                 'PreDeEmphBypass': '1' if ch.pre_de_emph_bypass else '0',
                 'TxFrequency': f'{ch.tx_freq_hz / 1_000_000:.6f}' if self._loses_tx_frequency(ch) else '',
                 'TxMode': ch.tx_modulation if ch.tx_modulation != ch.rx_modulation else '',
                 'Comment': '',
                 'URCALL': '',
                 'RPT1CALL': '',
                 'RPT2CALL': '',
                 'DVCODE': ''
            })
            
            rows.append(ch_row)
            
        if not rows:
            return ""
            
        output_df = pd.DataFrame(rows)
        chirp_cols = ['Location', 'Name', 'Frequency', 'Duplex', 'Offset', 'Tone', 'rToneFreq', 'cToneFreq', 'DtcsCode', 'DtcsPolarity', 'RxDtcsCode', 'CrossMode', 'Mode', 'TStep', 'Skip', 'Power', 'Comment', 'URCALL', 'RPT1CALL', 'RPT2CALL', 'DVCODE', 'Scan', 'TalkAround', 'Mute', 'Sign', 'TxDis', 'Bclo', 'PreDeEmphBypass', 'TxFrequency', 'TxMode']
        
        for col in chirp_cols:
            if col not in output_df.columns:
                output_df[col] = ''
        
        output_df = output_df[chirp_cols]

        return output_df.to_csv(index=False)

    @staticmethod
    def _loses_tx_frequency(ch):
        return ch.tx_dis and ch.tx_freq_hz > 0 and ch.tx_freq_hz != ch.rx_freq_hz

    def check(self, channels: List[Channel]) -> List[str]:
        warnings = []
        if any(self._loses_tx_frequency(ch) for ch in channels):
            warnings.append(
                "CHIRP can't store a transmit frequency for channels with transmit off. It is in the extra column "
                "TxFrequency, which this converter reads but CHIRP drops when it saves the file."
            )
        if any(ch.tx_modulation != ch.rx_modulation for ch in channels):
            warnings.append(
                "CHIRP can't use AM in one direction and FM in the other, so Mode is the receive mode. The transmit mode "
                "is in the extra column TxMode, which this converter reads but CHIRP drops when it saves the file."
            )
        return warnings

    def _tone_columns(self, tx, rx):
        """The reverse of _parse_tones. Unused columns get CHIRP's own defaults."""
        columns = {
            'Tone': '', 'rToneFreq': '88.5', 'cToneFreq': '88.5', 'DtcsCode': '023',
            'DtcsPolarity': 'NN', 'RxDtcsCode': '023', 'CrossMode': 'Tone->Tone'
        }
        if not tx and not rx:
            return columns

        tx_kind = '' if not tx else 'DTCS' if is_dcs_code(tx) else 'Tone'
        rx_kind = '' if not rx else 'DTCS' if is_dcs_code(rx) else 'Tone'
        if tx_kind == 'Tone' and not rx:
            columns['Tone'] = 'Tone'
        elif tx == rx:
            columns['Tone'] = 'TSQL' if tx_kind == 'Tone' else 'DTCS'
        else:
            columns['Tone'] = 'Cross'
            columns['CrossMode'] = f'{tx_kind}->{rx_kind}'

        if tx_kind == 'Tone':
            columns['rToneFreq'] = f'{tx:.1f}'
        elif tx_kind == 'DTCS':
            columns['DtcsCode'] = f'{int(tx):03d}'
        if rx_kind == 'Tone':
            columns['cToneFreq'] = f'{rx:.1f}'
        elif rx_kind == 'DTCS':
            columns['RxDtcsCode'] = f'{int(rx):03d}'
        return columns

