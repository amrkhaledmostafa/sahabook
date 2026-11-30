"""main.py - start SahaBook: python main.py --help"""
import sys

from saha.cli import main

if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:          # Ctrl+C before the command starts
        print("\nCancelled.", file=sys.stderr)
        sys.exit(130)
