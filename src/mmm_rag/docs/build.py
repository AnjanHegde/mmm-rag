"""Builds the readout deck and supporting documents from a brand's output tables.

Run:  python -m mmm_rag.docs.build [--brand brewbloom]
"""

import argparse

from mmm_rag.brand import get_brand
from mmm_rag.docs.build_deck import build_deck
from mmm_rag.docs.build_docs import build_docs
from mmm_rag.docs.facts import build_facts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--brand", help="brand folder name under brands/")
    brand = get_brand(parser.parse_args().brand)
    facts = build_facts(brand=brand)
    print(f"Wrote {build_deck(facts, brand=brand)}")
    for path in build_docs(facts, brand=brand):
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
