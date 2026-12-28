"""Départ de TagWright.exe : la fenêtre, avec un PDF s'il est donné."""
import multiprocessing
import sys

from tagwright.ui.app import main

if __name__ == "__main__":
    # Un lot relance ce programme pour chaque document.
    multiprocessing.freeze_support()
    main(next((a for a in sys.argv[1:] if a.lower().endswith(".pdf")), None))
