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
    tx_freq_from_duplex,
    duplex_from_freqs
)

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

            try:
                bw_val = float(row.get('tstep') or 25)
                ch.bandwidth_hz = int(bw_val * 1000) if bw_val < 3000 else int(bw_val)
            except ValueError:
                ch.bandwidth_hz = 25000

            ch.tx_sub_audio_hz = float(format_sub_audio_to_hz(row.get('rtonefreq', 0)))
            ch.rx_sub_audio_hz = float(format_sub_audio_to_hz(row.get('ctonefreq', row.get('ctonef', 0))))

            ch.tx_power = row.get('power') or 'M'
            ch.skip = is_true(row.get('skip', ''))

            # Flags aren't part of CHIRP's format. ChirpGenerator adds them (as "TalkAround").
            for flag in ['scan', 'talk_around', 'pre_de_emph_bypass', 'sign', 'tx_dis', 'bclo', 'mute']:
                value = row.get(flag.replace('_', ''), row.get(flag, ''))
                if is_true(value):
                    setattr(ch, flag, True)

            ch.rx_modulation = 'FM' if row.get('mode') in ('FM', 'F', '', None) else 'AM'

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
        elif duplex in ('+', '-'):
            if offset_hz == 0:
                ch.warnings.append(f"Duplex is '{duplex}' but there is no Offset, so the channel is simplex")
        elif duplex != 'split' or offset_hz == 0:
            ch.warnings.append(f"Can't tell where to transmit (Duplex '{duplex}'), so transmit is disabled")
            ch.tx_dis = True
            duplex = ''

        ch.tx_freq_hz = tx_freq_from_duplex(ch.rx_freq_hz, duplex, offset_hz)
        ch.duplex, ch.offset_hz = duplex_from_freqs(ch.tx_freq_hz, ch.rx_freq_hz)

class ChirpGenerator(BaseGenerator):
    def generate(self, channels: List[Channel]) -> str:
        if not channels:
            return ""
            
        rows = []
        for ch in channels:
            ch_row = {}
            ch_rel_name = ch.name
            ch_row['Name'] = ch_rel_name
            ch_row['Location'] = ch.location
            
            # Frequency is the receive frequency; Duplex and Offset say where to transmit
            ch_row['Frequency'] = f'{ch.rx_freq_hz / 1_000_000:.6f}'
            duplex, offset_hz = duplex_from_freqs(ch.tx_freq_hz, ch.rx_freq_hz)
            if ch.tx_dis:
                duplex, offset_hz = 'off', 0.0
            ch_row['Duplex'] = '' if duplex == 'none' else duplex
            ch_row['Offset'] = f'{offset_hz / 1_000_000:.6f}'

            tx_sub = ch.tx_sub_audio_hz
            if tx_sub > 0:
                ch_row['Tone'] = 'Tone'
                ch_row['rToneFreq'] = tx_sub
            else:
                ch_row['Tone'] = 'None'
                ch_row['rToneFreq'] = 0.0

            rx_sub = ch.rx_sub_audio_hz
            if rx_sub > 0:
                ch_row['cToneF'] = rx_sub
            else:
                ch_row['cToneF'] = 0.0
            
            ch_row['Mode'] = 'FM' if ch.rx_modulation == 'FM' else 'AM'
            ch_row['TStep'] = ch.bandwidth_hz / 1000
            ch_row['Power'] = format_power_to_chirp(ch.tx_power)
            
            ch_row.update({
                 'DtcsCode': '023',
                 'DtcsPolarity': 'NN',
                 'RxDtcsCode': '023',
                 'CrossMode': 'Tone->Tone',
                 'Skip': '1' if ch.skip else '0',
                 'Scan': '1' if ch.scan else '0',
                 'TalkAround': '1' if ch.talk_around else '0',
                 'Mute': '1' if ch.mute else '0',
                 'Sign': '1' if ch.sign else '0',
                 'TxDis': '1' if ch.tx_dis else '0',
                 'Bclo': '1' if ch.bclo else '0',
                 'PreDeEmphBypass': '1' if ch.pre_de_emph_bypass else '0',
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
        chirp_cols = ['Location', 'Name', 'Frequency', 'Duplex', 'Offset', 'Tone', 'rToneFreq', 'cToneF', 'DtcsCode', 'DtcsPolarity', 'RxDtcsCode', 'CrossMode', 'Mode', 'TStep', 'Skip', 'Power', 'Comment', 'URCALL', 'RPT1CALL', 'RPT2CALL', 'DVCODE', 'Scan', 'TalkAround', 'Mute', 'Sign', 'TxDis', 'Bclo', 'PreDeEmphBypass']
        
        for col in chirp_cols:
            if col not in output_df.columns:
                output_df[col] = ''
        
        output_df = output_df[chirp_cols]
        if 'Location' not in output_df.columns:
            output_df.insert(0, 'Location', range(len(output_df)))

        return output_df.to_csv(index=False)

