"""``python -m fiblock``: the installed version and the catalogue of fault types, events, effects and distributions."""
from . import __version__, catalogue


def main() -> None:
    print(f"fiblock {__version__}")
    print()
    print(catalogue())


if __name__ == "__main__":
    main()
