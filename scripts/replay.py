"""Audit a stored timeline. Reads accepted choices without starting a client."""

from argparse import ArgumentParser

from living_world.application.journal import Ledger
from living_world.application.library import home


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("--branch")
    args = parser.parse_args()
    db = Ledger(home())
    ids = [args.branch] if args.branch else [book.line for book in db.shelf()]
    for branch in ids:
        print(branch, db.replay(branch), "verified revisions")
    if not ids:
        print("No timelines found.")


if __name__ == "__main__":
    main()
