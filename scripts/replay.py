"""Audit a stored timeline. Reads accepted choices without starting a client."""

from argparse import ArgumentParser

from living_world.api import home
from living_world.persistence import Store


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("--branch")
    args = parser.parse_args()
    db = Store(home())
    ids = [args.branch] if args.branch else [str(g["id"]) for g in db.list()]
    for branch in ids:
        print(branch, db.replay(branch), "verified turns")
    if not ids:
        print("No timelines found.")


if __name__ == "__main__":
    main()
