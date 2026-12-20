#!/usr/bin/env python3
"""paper2deck entry point.

    python scripts/paper2deck.py run --input /input --out /app/output --work /app/work
"""
import sys

from paper2deck.cli import main

if __name__ == "__main__":
    sys.exit(main())
