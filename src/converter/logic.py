from typing import NamedTuple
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

class ConversionError(Exception):

    pass

def collect_warnings(channels: list, generator) -> str | None:
    """Combines parser and generator warnings into one message, one warning per line."""
    names_by_warning = {}
    for number, ch in enumerate(channels, start=1):
        for warning in channel_problems(ch):
            names_by_warning.setdefault(warning, []).append(ch.name or f"channel {number}")

    lines = []
    for warning, names in names_by_warning.items():
        shown = ", ".join(names[:5])
        if len(names) > 5:
            shown += f" and {len(names) - 5} more"
        lines.append(f"{warning} ({shown}).")
    lines += generator.check(channels)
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

def convert(content: str, input_format: str, output_format: str) -> Conversion:
    """Like convert_format, but also returns the channels, to preview them."""
    if not content:
        return Conversion("", None, [])

    if input_format == 'auto':
        input_format = detect_format(content)
    
    if input_format == 'auto':
        # If we still have 'auto', it means detection failed. 
        # We can't proceed without knowing the format.
        raise ConversionError("Couldn't recognise the input format. Check the file, or choose its format from the list.")

    try:
        # 1. Parse to internal channels
        channels = []
        if input_format == 'chirp':
            channels = ChirpParser().parse(content)
        elif input_format == 'btech':
            channels = BtechParser().parse(content)
        elif input_format == 'clipboard':
            channels = ClipboardParser().parse(content)
        else:
            raise ConversionError(f"Unsupported input format: {input_format}")

        if not channels:
            return Conversion("", None, [])
        
        # 2. Generate from channels
        if output_format == 'chirp':
            generator = ChirpGenerator()
        elif output_format == 'btech':
            generator = BtechGenerator()
        elif output_format == 'clipboard':
            generator = ClipboardGenerator()
        else:
            raise ConversionError(f"Unsupported output format: {output_format}")

        return Conversion(generator.generate(channels), collect_warnings(channels, generator), channels)

    except Exception as e:
        raise ConversionError(str(e))

