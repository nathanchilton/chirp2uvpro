import argparse
import os
import sys
import logging
from pathlib import Path

# "python src/cli/main.py" puts src/cli on the path, not the project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.converter.logic import PARSERS, GENERATORS, ConversionError, convert, decode_input

# Configure logging to stderr
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s: %(message)s',
    stream=sys.stderr
)
logger = logging.getLogger(__name__)

def main():
    parser = argparse.ArgumentParser(
        description="Chirp2UVPro CLI tool for radio frequency configuration conversion."
    )
    subparsers = parser.add_subparsers(dest='command', help='Subcommands')

    # 'convert' subcommand
    convert_parser = subparsers.add_parser('convert', help='Convert configuration between formats')
    convert_parser.add_argument(
        '--from', 
        dest='from_format', 
        required=True, 
        choices=PARSERS,
        help='Source format'
    )
    convert_parser.add_argument(
        '--to', 
        dest='to_format', 
        required=True, 
        choices=GENERATORS,
        help='Target format'
    )
    convert_parser.add_argument(
        '--input', 
        default='-',
        help='Input file (defaults to stdin)'
    )
    convert_parser.add_argument(
        '--output', 
        default='-',
        help='Output file (defaults to stdout)'
    )
    
    # Additional argument for clipboard format (json or csv)
    convert_parser.add_argument(
        '--clipboard-format', 
        choices=['json', 'csv'], 
        default='json', 
        help='Format for clipboard output (default: json)'
    )

    args = parser.parse_args()

    if args.command == 'convert':
        try:
            # Read the whole input before opening the output, even if the two paths are the same.
            data = sys.stdin.buffer.read() if args.input == '-' else Path(args.input).read_bytes()
            result = convert(decode_input(data), args.from_format, args.to_format,
                             clipboard_format=args.clipboard_format)
            if not result.channels:
                raise ConversionError("No channels found in input.")

            for warning in (result.warning or '').splitlines():
                logger.warning(warning)

            output = result.output.encode('utf-8')
            if args.output == '-':
                sys.stdout.buffer.write(output)
            else:
                if not output.endswith(b'\n'):
                    output += b'\n'
                Path(args.output).write_bytes(output)

        except Exception as e:
            logger.error(f"Error during conversion: {e}")
            sys.exit(1)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
