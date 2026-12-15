"""Builds the readout deck and supporting documents from the current output tables.

Run:  python -m mmm_rag.docs.build
"""

from mmm_rag.docs.build_deck import build_deck
from mmm_rag.docs.build_docs import build_docs
from mmm_rag.docs.facts import build_facts


def main() -> None:
    facts = build_facts()
    print(f"Wrote {build_deck(facts)}")
    for path in build_docs(facts):
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
