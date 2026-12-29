# Clipboard Format

The text that the BTECH UV-Pro app copies when channels are shared, and reads when it starts. Code: `src/converter/clipboard.py`.

## Structure

The prefix `Copy this text and start BTECH UV`, followed directly by a JSON object. Its `chs` array holds one object per channel.

BTECH doesn't document the fields. These meanings come from comparing `tests/data/example_clipboard_format.txt` with `tests/data/ham_and_gmrs.csv`, which hold the same 30 channels.

| Field | Description |
| --- | --- |
| `n` | Channel name. |
| `rf` | Receive frequency in MHz, as a string. |
| `tf` | Transmit frequency in MHz, as a string. Left out for simplex channels. |
| `ts` | Transmit tone or code: CTCSS in Hz x 100 (`13180` is 131.8 Hz), or the DCS code itself. Left out if there is none. |
| `rs` | Receive tone or code, in the same form. Left out if there is none. |
| `w` | `0` for narrow (12.5 kHz). Left out for wide (25 kHz). |
| `s` | `1` if the channel is scanned. Otherwise left out. |
| `m` | `1` if the channel is muted. Otherwise left out. |
| `id` | Signaling, `1` for on. **Inferred:** the sample only contains `1`. |
| `p` | Power, `0` for high. The sample only contains `0`, so the other values are **unknown**. |

## Limits

The converter gives a warning when these apply:

- Power is always written as high. Set lower levels in the app.
- A channel can't be marked receive-only. Turn transmit off in the app.
- AM can't be carried over. Set the modulation in the app.

## Example

```text
Copy this text and start BTECH UV{"chs":[{"n":"N5RCA","rf":"146.780","tf":"146.180","ts":13180,"s":1,"id":1,"p":0}]}
```

## CSV variant

The CLI option `--clipboard-format csv` writes the same prefix followed by CSV, with the columns `name`, `tx_freq_hz`, `rx_freq_hz`, `tx_sub_audio_hz` and `rx_sub_audio_hz`. Despite their names, the frequency columns are in MHz. This is the converter's own format, not the app's.
