from typing import NamedTuple
from .base import ConversionError
from .parsers import (
    ClipboardParser,
    ChirpParser,
    BtechParser,
    ChirpGenerator,
    BtechGenerator,
    ClipboardGenerator
)
from .preview import channel_problems
from .utils import read_csv_rows

CONTENT_PREFIXES = [
    'Copy this text and start BTECH UV', 'Copy this text and start BWE/BTECH JSON',
    'BWE/BTECH JSON', 'BWE/BCR JSON', 'BWE/BTECH CSV', 'B1TECH UV', 'BTECH UV',
]

def decode_input(data: bytes) -> str:
    """CHIRP and the UV-Pro app write UTF-8. Spreadsheets may save as Windows-1252 instead."""
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('cp1252', errors='replace')

def detect_format(content: str) -> str:
    """Recognises a format by its header. Returns 'auto' if it matches none of them."""
    content = (content or '').strip().lstrip('\ufeff')
    for prefix in CONTENT_PREFIXES:
        if content.startswith(prefix):
            content = content[len(prefix):].lstrip()
            break

    if content.startswith(('{', '[')):
        return 'clipboard'

    rows = read_csv_rows(content)
    columns = list(rows[0]) if rows else []
    if 'tx_freq_hz' in columns or 'rx_freq_hz' in columns:
        return 'clipboard'
    if any(c.startswith('tx_freq') for c in columns) and any(c.startswith('rx_freq') for c in columns):
        return 'btech'
    if 'frequency' in columns:
        return 'chirp'
    return 'auto'

PARSERS = {'chirp': ChirpParser, 'btech': BtechParser, 'clipboard': ClipboardParser}
GENERATORS = {'chirp': ChirpGenerator, 'btech': BtechGenerator, 'clipboard': ClipboardGenerator}

# Each group becomes a file, so this stops one request from creating thousands of them
MAX_GROUPS = 50

def channel_warning_lines(numbered_channels) -> list[str]:
    """Describes each problem once, with the names of the channels that have it."""
    names_by_warning = {}
    for number, ch in numbered_channels:
        for warning in channel_problems(ch):
            names_by_warning.setdefault(warning, []).append(ch.name or f"channel {number}")

    lines = []
    for warning, names in names_by_warning.items():
        shown = ", ".join(names[:5])
        if len(names) > 5:
            shown += f" and {len(names) - 5} more"
        lines.append(f"{warning} ({shown}).")
    return lines

def collect_warnings(channels: list, generator) -> str | None:
    """Combines parser and generator warnings into one message, one warning per line."""
    lines = channel_warning_lines(enumerate(channels, start=1)) + generator.check(channels)
    return "\n".join(lines) or None

def clipboard_to_internal_wrapper(text_content: str) -> tuple[list, str | None]:
    """Wrapper for ClipboardParser to maintain backward compatibility."""
    try:
        return ClipboardParser().parse(text_content), None
    except Exception as e:
        return [], str(e)

def clipboard_to_btech(text_content: str) -> tuple[str, str | None]:
    """Wrapper for ClipboardParser and BtechGenerator to maintain backward compatibility."""
    if not text_content:
        return "", None
    try:
        parser = ClipboardParser()
        generator = BtechGenerator()
        channels = parser.parse(text_content)
        if not channels:
            return "", None
        return generator.generate(channels), collect_warnings(channels, generator)
    except Exception as e:
        return "", str(e)

def internal_to_btech_csv(channels: list) -> tuple[str, str | None]:
    """Wrapper for BtechGenerator to maintain backward compatibility."""
    try:
        generator = BtechGenerator()
        return generator.generate(channels), collect_warnings(channels, generator)
    except Exception as e:
        return "", str(e)

def chirp_to_btech(csv_content: str) -> tuple[str, str | None]:
    """Wrapper for ChirpParser and BtechGenerator to maintain backward compatibility."""
    if not csv_content:
        return "", None
    
    try:
        return convert_format(csv_content, 'chirp', 'btech')
    except ConversionError as e:
        return "", str(e)
    except Exception as e:
        return "", str(e)

def btech_to_chirp(csv_content: str) -> tuple[str, str | None]:
    """Wrapper for BtechParser and ChirpGenerator to maintain backward compatibility."""
    if not csv_content:
        return "", None
    
    try:
        return convert_format(csv_content, 'btech', 'chirp')
    except ConversionError as e:
        return "", str(e)
    except Exception as e:
        return "", str(e)

def internal_to_clipboard(channels: list) -> tuple[str, str | None]:
    """Wrapper for ClipboardGenerator to maintain backward compatibility."""
    if not channels:
        return "", None

    try:
        generator = ClipboardGenerator()
        return generator.generate(channels), collect_warnings(channels, generator)
    except Exception as e:
        return "", str(e)

class Conversion(NamedTuple):
    output: str
    warning: str | None
    channels: list

def convert_format(content: str, input_format: str, output_format: str) -> tuple[str, str | None]:
    """Unified conversion function that handles any supported format combination."""
    result = convert(content, input_format, output_format)
    return result.output, result.warning

def parse_channels(content: str, input_format: str) -> list:
    if input_format == 'auto':
        input_format = detect_format(content)
    if input_format == 'auto':
        raise ConversionError("Couldn't recognise the input format. Check the file, or choose its format from the list.")
    if input_format not in PARSERS:
        raise ConversionError(f"Unsupported input format: {input_format}")
    try:
        return PARSERS[input_format]().parse(content)
    except Exception as e:
        raise ConversionError(str(e))

def make_generator(output_format: str, *, clipboard_format: str = 'json'):
    if output_format not in GENERATORS:
        raise ConversionError(f"Unsupported output format: {output_format}")
    if output_format == 'clipboard':
        return GENERATORS[output_format](format=clipboard_format)
    return GENERATORS[output_format]()

def convert(content: str, input_format: str, output_format: str, *, clipboard_format: str = 'json') -> Conversion:
    """Like convert_format, but also returns the channels."""
    channels = parse_channels(content, input_format) if content else []
    if not channels:
        return Conversion("", None, [])
    generator = make_generator(output_format, clipboard_format=clipboard_format)
    try:
        return Conversion(generator.generate(channels), collect_warnings(channels, generator), channels)
    except Exception as e:
        raise ConversionError(str(e))

class Group(NamedTuple):
    channel_numbers: list[int]
    output: str

class GroupedConversion(NamedTuple):
    groups: list[Group]
    warning: str | None
    channels: list

def convert_in_groups(content: str, input_format: str, output_format: str, selected: set[int] | None = None) -> GroupedConversion:
    """
    Converts the selected channels, or all of them, into as many groups as the output format needs.

    Channels are numbered from 1, in the order of the input. All of them are returned, so that
    the ones which are not selected can still be shown.
    """
    channels = parse_channels(content, input_format) if content else []
    if not channels:
        return GroupedConversion([], None, [])
    generator = make_generator(output_format)

    chosen = [(number, ch) for number, ch in enumerate(channels, start=1) if selected is None or number in selected]
    if not chosen:
        return GroupedConversion([], "Choose at least one channel.", channels)
    size = generator.group_size or len(chosen)
    if len(chosen) > size * MAX_GROUPS:
        return GroupedConversion([], f"Choose at most {size * MAX_GROUPS} channels at a time.", channels)

    try:
        groups = []
        lines = channel_warning_lines(chosen)
        for start in range(0, len(chosen), size):
            members = chosen[start:start + size]
            members_channels = [ch for _, ch in members]
            groups.append(Group([number for number, _ in members], generator.generate(members_channels)))
            lines += generator.check(members_channels)
        # Several groups can have the same problem
        return GroupedConversion(groups, "\n".join(dict.fromkeys(lines)) or None, channels)
    except Exception as e:
        raise ConversionError(str(e))
