"""Evidence cards: each claim about a calculation, the kind of evidence behind it, and a run of its check.

    model.py   the card, the run and the rules that keep a card from claiming more than its evidence
    cards.py   the cards, written by hand and holding no number
    run.py     runs a card's check and returns the run
    checks.py  checks that need nothing but the engine

The contract in words is docs/evidence_cards.md. Nothing here is served or stored yet: no route, no table.
"""
from evidence.cards import CARDS, by_id
from evidence.model import Card, Check, Level, Measurement, Proof, Run, Signoff, state
from evidence.run import run

__all__ = ["CARDS", "by_id", "Card", "Check", "Level", "Measurement", "Proof", "Run", "Signoff", "state", "run"]
