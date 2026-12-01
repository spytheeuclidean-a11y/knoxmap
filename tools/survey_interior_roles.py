"""Which catalog roles mention a keyword: the interior survey behind docs/RUSSIA_TILE_SURVEY.md."""
import sys

from knoxbuild import catalog


def _names() -> set[str]:
    floors = {k for k in vars(catalog) if k.startswith("FLOOR_")}
    return set(catalog.FURNITURE) | set(catalog.RUS_FURNITURE) | set(catalog.RUS_TABLETOP) | floors


def survey(keywords: list[str]) -> dict[str, list[str]]:
    """Map each keyword to the sorted role names containing it, case-insensitively."""
    names = _names()
    return {k: sorted(n for n in names if k.lower() in n.lower()) for k in keywords}


def main(argv: list[str] | None = None) -> None:
    for k, hits in survey(argv if argv is not None else sys.argv[1:]).items():
        print(f"{k} ({len(hits)}): {', '.join(hits) or '-'}")


if __name__ == "__main__":
    main()
