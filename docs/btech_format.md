# BTECH Format

The CSV format that the BTECH UV-Pro app imports and exports. Code: `src/converter/btech.py`. See also BTECH's [import guide](https://baofengtech.com/your-complete-channel-import-guide-for-gmrs-pro-uv-pro/) and the exported sample `tests/data/ham_and_gmrs.csv`.

It is not the same as [CHIRP's format](chirp_format.md): transmit and receive frequencies each have a column, so there is no duplex or offset.

## Columns

| Column | Description |
| --- | --- |
| `title` | Channel name. |
| `tx_freq` | Transmit frequency in Hz. |
| `rx_freq` | Receive frequency in Hz. |
| `tx_sub_audio(CTCSS=freq/DCS=number)` | Tone or code that is transmitted, see below. |
| `rx_sub_audio(CTCSS=freq/DCS=number)` | Tone or code needed to open the squelch. |
| `tx_power(H/M/L)` | High, medium or low power. |
| `bandwidth(12500/25000)` | Bandwidth in Hz. |
| `scan(0=OFF/1=ON)` | Include the channel when scanning. The opposite of CHIRP's `Skip`, see [CHIRP's format](chirp_format.md#skip-and-scan). |
| `talk around(0=OFF/1=ON)` | Talk-around. |
| `pre_de_emph_bypass(0=OFF/1=ON)` | Bypass pre-emphasis and de-emphasis. |
| `sign(0=OFF/1=ON)` | Signaling. |
| `tx_dis(0=OFF/1=ON)` | Disable transmit. |
| `bclo(0=OFF/1=ON)` | Busy channel lockout. |
| `mute(0=OFF/1=ON)` | Mute. |
| `rx_modulation(0=FM/1=AM)` | Receive modulation. |
| `tx_modulation(0=FM/1=AM)` | Transmit modulation. |

### Tones

- `0`: none
- CTCSS: the tone in Hz x 100, so `13180` is 131.8 Hz
- DCS: the code itself, so `23` is DCS 023

## Limits

- The radio holds 30 channels per group. The web page makes one file per group. The command line converts only the first 30, with a warning.
- There is no column for location, skip, duplex or offset, so these aren't written.
- CHIRP's power in watts becomes `H` (4 W or more), `M` (over 1 W) or `L`.
- Names starting with `=`, `+`, `-` or `@` get a leading apostrophe, so that spreadsheets don't run them as formulas. It is removed when the file is read by this converter.

## Example

Receives on 146.78 MHz, and transmits on 146.18 MHz with a 131.8 Hz tone:

```csv
title,tx_freq,rx_freq,tx_sub_audio(CTCSS=freq/DCS=number),rx_sub_audio(CTCSS=freq/DCS=number),tx_power(H/M/L),bandwidth(12500/25000),scan(0=OFF/1=ON),talk around(0=OFF/1=ON),pre_de_emph_bypass(0=OFF/1=ON),sign(0=OFF/1=ON),tx_dis(0=OFF/1=ON),bclo(0=OFF/1=ON),mute(0=OFF/1=ON),rx_modulation(0=FM/1=AM),tx_modulation(0=FM/1=AM)
N5RCA,146180000,146780000,13180,0,H,25000,1,0,0,1,0,0,0,0,0
```
