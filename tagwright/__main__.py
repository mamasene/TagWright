"""python -m tagwright : la fenêtre, ou une commande (audit, fix, report)."""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
