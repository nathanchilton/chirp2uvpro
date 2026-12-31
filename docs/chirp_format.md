# CHIRP Format

The CSV format that [CHIRP](https://chirpmyradio.com) imports and exports. Code: `src/converter/chirp.py`.

`Frequency` is the **receive** frequency. `Duplex` and `Offset` say where to transmit.

## Columns

| Column | Description |
| --- | --- |
| `Location` | Channel number. Must be a whole number. |
| `Name` | Channel name. |
| `Frequency` | Receive frequency in MHz. |
| `Duplex` | Where to transmit, see below. |
| `Offset` | Distance in MHz from the receive to the transmit frequency. For `split`, the transmit frequency itself. |
| `Tone` | Tone mode, see below. It decides which of the tone and code columns apply. |
| `rToneFreq` | CTCSS tone in Hz that is transmitted (to open the repeater) in `Tone` mode. |
| `cToneFreq` | CTCSS tone in Hz used in both directions in `TSQL` mode. |
| `DtcsCode` | DCS code. |
| `DtcsPolarity` | DCS polarity for transmit, then receive. Each is `N` (normal) or `R` (reversed). |
| `RxDtcsCode` | Receive DCS code, used by some `Cross` modes. |
| `CrossMode` | For `Cross` mode: transmit type, `->`, receive type. |
| `Mode` | `FM`, `NFM`, `AM` or `NAM`. The `N` modes are narrow (12.5 kHz). |
| `TStep` | Tuning step in kHz. It is **not** the bandwidth, and is ignored. |
| `Skip` | `S` to skip the channel when scanning, see below. |
| `Power` | Transmit power, such as `5.0W`. |
| `Comment`, `URCALL`, `RPT1CALL`, `RPT2CALL`, `DVCODE` | Ignored, and written empty. |

### Duplex

| `Duplex` | Transmit frequency |
| --- | --- |
| empty | Same as `Frequency` |
| `+` | `Frequency` + `Offset` |
| `-` | `Frequency` - `Offset` |
| `split` | `Offset` |
| `off` | None: transmit is disabled |

With any other value, or `split` without an `Offset`, transmit is disabled and a warning is given.

### Tone modes

Unused columns still hold defaults such as `88.5` and `023`, so they mean nothing unless the mode uses them.

| `Tone` | Transmit | Receive |
| --- | --- | --- |
| empty | nothing | nothing |
| `Tone` | `rToneFreq` | nothing |
| `TSQL` | `cToneFreq` | `cToneFreq` |
| `DTCS` | `DtcsCode` | `DtcsCode` |
| `Cross` | The part of `CrossMode` before `->`: `Tone` uses `rToneFreq`, `DTCS` uses `DtcsCode` | The part after `->`: `Tone` uses `cToneFreq`, `DTCS` uses `RxDtcsCode` |

`TSQL-R` and `DTCS-R` aren't supported: no tones are set, and a warning is given. Reversed DCS polarity can't be carried over, so the normal code is used, with a warning.

### Skip and scan

The UV-Pro has the opposite setting, `scan`. When a CHIRP file is read:

| `Scan` (extra column) | `Skip` | UV-Pro `scan` |
| --- | --- | --- |
| missing or empty | `S` | off |
| missing or empty | anything else, such as empty or `P` (priority) | on |
| `0` or `1` | any | the `Scan` value |

Channels with `scan` off are written with `Skip` = `S`, because CHIRP doesn't use the `Scan` column.

## Extra columns

Files written by this converter end with `Scan`, `TalkAround`, `Mute`, `Sign`, `TxDis`, `Bclo` and `PreDeEmphBypass` (`0` or `1`). They aren't part of CHIRP's format. They keep the UV-Pro's settings when a file is converted to CHIRP and back.

Two more columns hold values that CHIRP has no place for. They are empty on other channels, and a warning is given when one is used:

- `TxFrequency`: the transmit frequency in MHz of a channel with transmit off (`Duplex` = `off`), if it differs from `Frequency`.
- `TxMode`: `FM` or `AM`, if transmit differs from receive. `Mode` is then the receive mode.

CHIRP ignores the extra columns, and leaves them out when it saves the file.

## Example

Receives on 146.78 MHz, and transmits on 146.18 MHz with a 131.8 Hz tone:

```csv
Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,DtcsCode,DtcsPolarity,RxDtcsCode,CrossMode,Mode,TStep,Skip,Power,Comment,URCALL,RPT1CALL,RPT2CALL,DVCODE
1,N5RCA,146.780000,-,0.600000,Tone,131.8,131.8,023,NN,023,Tone->Tone,FM,5.00,,5.0W,,,,,
```
