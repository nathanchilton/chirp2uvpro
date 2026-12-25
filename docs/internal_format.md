# Internal Channel Format Specification

This document specifies the internal representation of radio channels used throughout the `chirp2uvpro` application. All parsers (`BaseParser`) return a list of `Channel` objects, and all generators (`BaseGenerator`) accept one.

## Data Structure

A channel is a `Channel` dataclass, defined in `src/converter/models.py`.

## Channel Fields

| Field | Type | Description |
| --- | --- | --- |
| `name` | `str` | The name of the channel/repeater. |
| `location` | `str` | The location or index of the channel. |
| `tx_freq_hz` | `float` | Transmit frequency in Hertz. |
| `rx_freq_hz` | `float` | Receive frequency in Hertz. |
| `offset_hz` | `float` | Distance in Hertz from `rx_freq_hz` to `tx_freq_hz`. For `'split'`, the transmit frequency itself. |
| `duplex` | `str` | Where `tx_freq_hz` is relative to `rx_freq_hz`: `'+'`, `'-'`, `'split'` or `'none'`. |
| `tx_sub_audio_hz` | `float` | Transmitted CTCSS tone in Hertz, or DCS code number. |
| `rx_sub_audio_hz` | `float` | Received CTCSS tone in Hertz, or DCS code number. |
| `tx_power` | `str` | Transmit power level (e.g., `'5.0W'`, `'0.5W'`, `'M'`). |
| `bandwidth_hz` | `int` | Channel bandwidth in Hertz: `12500` or `25000`. |
| `scan` | `bool` | Whether scanning is enabled for this channel. |
| `talk_around` | `bool` | Whether talk-around mode is enabled. |
| `pre_de_emph_bypass` | `bool` | Whether pre/de-emphasis bypass is enabled. |
| `sign` | `bool` | Whether signaling is enabled. |
| `tx_dis` | `bool` | Whether transmit disable is enabled. |
| `bclo` | `bool` | Whether BCLO (Busy Channel Lockout) is enabled. |
| `mute` | `bool` | Whether mute is enabled. |
| `rx_modulation` | `str` | Receive modulation: `'FM'` or `'AM'`. |
| `tx_modulation` | `str` | Transmit modulation: `'FM'` or `'AM'`. |
| `skip` | `bool` | Whether the channel should be skipped. |
| `warnings` | `list` | Problems found while parsing the channel, to show to the user. |
| `extra_fields` | `dict` | Not used by the current parsers and generators. |

## Implementation Notes

- **Frequency Normalization**: All frequencies must be in Hertz (`float`).
- **Sub-audio**: `0.0` means none. Tones and DCS codes share a field: `is_dcs_code` in `utils.py` tells them apart.
- **Transmit and receive**: `tx_freq_hz` and `rx_freq_hz` are what matter. `duplex` and `offset_hz` only describe them, and the generators don't rely on them.
- **Duplex**: If `duplex` is `'none'`, then `rx_freq_hz` should be equal to `tx_freq_hz` and `offset_hz` should be `0.0`.
- **Power**: Parsers may keep a level or a number of watts. Generators convert it, using `normalize_power`.
