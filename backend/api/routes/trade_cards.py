"""
trade_cards.py — trades shared into chat rooms, and countersigned from there.

A trade card is a chat message carrying one trade's canonical record: the
exact terms the two parties sign (economics + both LEIs; no book, desk or
strategy). Only the booking firm can share it, and only into a room whose
people come from exactly the two parties.

The counterparty reviews the terms from their side, sees whether they match
a booking in their own book, and countersigns with THEIR wallet. Rijeka never
holds that key: a firm admin registers the wallet's address by signing a
challenge with it, and the countersignature must recover to that address.

GET  /api/chat/signer                     your firm's LEIs and registered signing addresses
POST /api/chat/signer/challenge           text to sign with the wallet being registered
POST /api/chat/signer                     {address, message, signature}: register (firm ADMIN)
GET  /api/chat/rooms/{id}/shareable-trades  your trades you could share into this room
POST /api/chat/rooms/{id}/trades          {trade_id}: share a trade card (idempotent per room)
GET  /api/chat/trades/{id}/send-status    from the trade window: can it go to the counterparty, and where it already went
POST /api/chat/trades/{id}/send           send it: reuse your room with that firm (or open one) and post the card once
GET  /api/chat/cards/{message_id}         live card state, from the viewer's side
POST /api/chat/cards/{message_id}/countersign  {address, signature, trade_hash, book_mirror}
POST /api/chat/cards/{message_id}/book-mirror  book a confirmed trade into the counterparty's own blotter,
                                               or link their own matching booking to it (it takes the UTI)
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from eth_account import Account
from eth_account.messages import encode_defunct
from eth_utils import is_address, to_checksum_address
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.routes import chat
from api.routes.chain import (
    _canonical_for, _eip712_ctx, _hexb, _latest_confirmed_event, _resolve_parties,
    attested_version, countersign_trade, ensure_uti, registered_signer, trade_parts,
)
from chain.canonical import RATES_OPTIONS, trade_hash as trade_hash_of
from chain.signing import confirmation_typed_data, eip712_digest, sign
from api.routes.booking import BookingRequest, LegInput, book_trade
from api.routes.trade_events import _apply_lifecycle_transition
from db.models import (
    ChatMessage, ChatRoom, ChatRoomMember, Counterparty, Firm, FirmLei, FirmMember,
    LegalEntity, Trade, TradeLeg,
)
from db.session import get_db
from middleware.auth import verify_token

log = logging.getLogger("rijeka.cards")
router = APIRouter(prefix="/api/chat", tags=["chat"])

CHALLENGE_PREFIX = "Rijeka: register signing wallet"
CHALLENGE_TTL_S = 600
# removed once the migration 2026-11-17_im_model_default.sql has run
OLD_IM_DEFAULT = "SIMM"   # a record from before 0.30.3 carries the column's old default


# ── Parties ──────────────────────────────────────────────────────────────────

def _cp_lei(db: Session, trade: Trade) -> Optional[str]:
    cp = db.get(Counterparty, trade.counterparty_id) if trade.counterparty_id else None
    if cp is None or cp.legal_entity_id is None:
        return None
    le = db.get(LegalEntity, cp.legal_entity_id)
    return le.lei if le else None


def _firm_of_lei(db: Session, lei: Optional[str]) -> Optional[Firm]:
    claim = db.get(FirmLei, lei) if lei else None
    return db.get(Firm, claim.firm_id) if claim else None


def _firm_of_user(db: Session, user_id) -> Optional[Firm]:
    m = db.query(FirmMember).filter(FirmMember.user_id == user_id).first()
    return db.get(Firm, m.firm_id) if m else None


def _room_firm_ids(db: Session, room_id) -> set:
    """Firms of the people in the room or invited to it: an invite still means the room is theirs."""
    return {m.firm_id for m in db.query(ChatRoomMember).filter(
        ChatRoomMember.room_id == room_id, ChatRoomMember.status.in_(("JOINED", "INVITED")))}


def room_has_trade_cards(db: Session, room_id) -> bool:
    return db.query(ChatMessage.id).filter(
        ChatMessage.room_id == room_id, ChatMessage.card["type"].astext == "trade").first() is not None


# ── Canonical record → what a person reads ──────────────────────────────────

def _pct(x) -> Optional[str]:
    try:
        return f"{float(x) * 100:.6f}".rstrip("0").rstrip(".") + "%"
    except (TypeError, ValueError):
        return None


def _flip(direction: Optional[str]) -> Optional[str]:
    return {"PAY": "RECEIVE", "RECEIVE": "PAY"}.get((direction or "").upper(), direction)


def _party_names(parts: tuple) -> dict:
    """LEI -> display name for the two parties (schema v2 carries LEIs only), from trade_parts()."""
    own, _, cp_id, _ = parts
    return {own.lei: own.name, cp_id.get("lei"): cp_id.get("name")}


def summarise(payload: dict, viewer_lei: str, names: Optional[dict] = None) -> dict:
    """
    The signed terms, phrased for one party ("you pay / you receive").
    v2 names each leg's payer and receiver, so this is a lookup. v1 carries
    the booker's directions, flipped for the counterparty.
    """
    names = names or {}
    t = payload["trade"]
    if payload.get("schema_version", 1) >= 2:
        other = next((p for p in payload["parties"] if p != viewer_lei), None)
        you, them = {"lei": viewer_lei, "name": names.get(viewer_lei)}, {"lei": other, "name": names.get(other)}
        side = lambda l: "PAY" if l.get("payer") == viewer_lei else "RECEIVE"
        index = lambda l: l.get("index")
    else:
        p = payload["parties"]
        booker = p["own"].get("lei") == viewer_lei
        you, them = (p["own"], p["counterparty"]) if booker else (p["counterparty"], p["own"])
        side = lambda l: l.get("direction") if booker else _flip(l.get("direction"))
        index = lambda l: l.get("forecast_curve_id") or (t.get("terms") or {}).get("float_index")
    legs = []
    # A product record (FX forward, NDF, FX option, digital-asset forward or option) has no legs:
    # one block of terms with a buyer and a seller, read as "you buy" / "you sell".
    product = None
    P = payload.get("product")
    if P:
        you_lei = you.get("lei")
        product = {"name": P.get("product"), "you": "BUY" if P.get("buyer") == you_lei else "SELL",
                   "fields": {k: v for k, v in P.items() if k not in ("product", "buyer", "seller") and v is not None and v != ""}}
    for l in payload.get("legs") or []:
        fixed = (l.get("leg_type") or "").upper() == "FIXED"
        try:
            spread_bp = round(float(l.get("spread") or 0) * 10000, 4)
        except (TypeError, ValueError):
            spread_bp = None
        legs.append({
            "leg_type": l.get("leg_type"), "you": side(l), "currency": l.get("currency"),
            "notional": l.get("notional"),
            "rate": _pct(l.get("fixed_rate")) if fixed else None,
            "index": None if fixed else index(l),
            "spread_bp": None if fixed else spread_bp,
            "day_count": l.get("day_count"), "frequency": l.get("payment_frequency"),
            "reset": l.get("reset_frequency"),
        })
    legs.sort(key=lambda l: (str(l["leg_type"]).upper() != "FIXED"))   # fixed first, for reading; the record orders by content
    # Options written on a leg (a cap, a floor, a collar, a capped swap): the kind, the strike and who bought each.
    embedded = []
    if payload.get("schema_version", 1) >= 2:
        for l in payload.get("legs") or []:
            for e in l.get("embedded_options") or []:
                embedded.append({"type": e.get("type"), "strike": _pct(e.get("default_strike")),
                                 "you": "BUY" if e.get("buyer") == you.get("lei") else "SELL"})
    # An option on a rate (record v3): who bought it, and its terms. A swaption's legs are the swap it delivers.
    option = None
    O = payload.get("option")
    if O:
        you_lei = you.get("lei")
        option = {"type": O.get("type"), "you": "BUY" if O.get("buyer") == you_lei else "SELL",
                  "premium": None if O.get("premium_amount") is None else ("PAY" if (O.get("premium_payer") or O.get("buyer")) == you_lei else "RECEIVE"),
                  "fields": {k: v for k, v in O.items() if k not in ("type", "buyer", "seller", "premium_payer", "premium_receiver") and v is not None and v != ""}}
    return {
        "instrument": t.get("instrument_type"), "structure": t.get("structure"),
        "notional": t.get("notional"), "ccy": t.get("notional_ccy"),
        "trade_date": t.get("trade_date"), "effective_date": t.get("effective_date"),
        "maturity_date": t.get("maturity_date"), "legs": legs, "product": product, "option": option, "embedded": embedded,
        "you": you, "them": them, "uti": payload.get("uti"),
    }


def compare(shared: dict, theirs: dict) -> list[dict]:
    """
    Breaks between the shared v2 record and the counterparty's own booking,
    also as v2. Both are the same object when the bookings agree, so this is
    a field diff. The UTI is left out: a booking made before the trade was
    shared carries its own; the economics are what must agree.
    """
    breaks = []
    for f in sorted(set(shared["trade"]) | set(theirs["trade"])):
        if shared["trade"].get(f) != theirs["trade"].get(f):
            breaks.append({"field": f, "shared": shared["trade"].get(f), "yours": theirs["trade"].get(f)})
    if shared["parties"] != theirs["parties"]:
        breaks.append({"field": "parties", "shared": " / ".join(shared["parties"]), "yours": " / ".join(theirs["parties"])})
    sp, tp = shared.get("product") or {}, theirs.get("product") or {}
    for f in sorted(set(sp) | set(tp)):
        if sp.get(f) != tp.get(f):
            label = {"buyer": "who buys", "seller": "who sells"}.get(f, f)
            breaks.append({"field": label, "shared": sp.get(f), "yours": tp.get(f)})
    so, to = shared.get("option") or {}, theirs.get("option") or {}      # an option on a rate (record v3)
    for f in sorted(set(so) | set(to)):
        if so.get(f) != to.get(f):
            label = {"buyer": "who buys the option", "seller": "who sells the option", "premium_payer": "who pays the premium",
                     "premium_receiver": "who receives the premium"}.get(f, f"option {f}")
            breaks.append({"field": label, "shared": so.get(f), "yours": to.get(f)})
    key = lambda l: ((l.get("leg_type") or "").upper(), l.get("currency"), l.get("index"))
    mine = {}
    for l in theirs.get("legs") or []:
        mine.setdefault(key(l), []).append(l)
    for l in shared.get("legs") or []:
        name = f"{key(l)[0]} leg"
        cands = mine.get(key(l)) or []
        if not cands:
            breaks.append({"field": name, "shared": "present", "yours": "missing"}); continue
        # the candidate with the fewest differences (a basis swap has two FLOAT legs)
        diff = lambda c: [f for f in sorted(set(l) | set(c)) if l.get(f) != c.get(f)]  # noqa: B023  (called within this iteration only)
        best = min(cands, key=lambda c: len(diff(c)))
        cands.remove(best)
        for f in diff(best):
            label = {"payer": "who pays", "receiver": "who receives"}.get(f, f)
            breaks.append({"field": f"{name} {label}", "shared": l.get(f), "yours": best.get(f)})
    for rest in mine.values():
        for l in rest:
            breaks.append({"field": f"{key(l)[0]} leg", "shared": "missing", "yours": "present"})
    return breaks


def _best_own_booking(db: Session, shared: dict, cp_firm: Firm, booker_firm: Firm):
    """
    Look for the counterparty's own booking of this trade: trades booked by
    their people against the booker's LEIs. (trade, breaks, hash) of the best
    candidate, or None.
    """
    members = [m.user_id for m in db.query(FirmMember).filter(FirmMember.firm_id == cp_firm.id)]
    booker_leis = {l.lei for l in db.query(FirmLei).filter(FirmLei.firm_id == booker_firm.id)}
    if not members:
        return None
    candidates = db.query(Trade).filter(Trade.user_id.in_(members), Trade.status != "CANCELLED").all()
    # A booking that carries the UTI of another of the booker's trades is already
    # their side of that trade (e.g. booked from its countersignature): not a candidate.
    booker_members = [m.user_id for m in db.query(FirmMember).filter(FirmMember.firm_id == booker_firm.id)]
    other_utis = {t.uti for t in candidates if t.uti} - {shared.get("uti")}
    paired = {u for (u,) in db.query(Trade.uti).filter(Trade.uti.in_(other_utis), Trade.user_id.in_(booker_members))} \
        if other_utis and booker_members else set()
    best = None
    for t in candidates:
        if t.uti in paired or _cp_lei(db, t) not in booker_leis:
            continue
        try:
            # under the version of the shared record: two bookings are compared as the same kind of record
            theirs, h = _canonical_for(db, t, shared.get("schema_version"))
        except HTTPException:
            continue
        b = compare(shared, theirs)
        if best is None or len(b) < len(best[1]):
            best = (t, b, _hexb(h))
    return best


def _match_in_book(db: Session, shared: dict, cp_firm: Firm, booker_firm: Firm) -> dict:
    best = _best_own_booking(db, shared, cp_firm, booker_firm)
    if best is None:
        return {"status": "NO_BOOKING"}
    t, b, their_hash = best
    # Same UTI and same terms: their own booking hashes to exactly what is being signed.
    return {"status": "MATCH" if not b else "BREAKS", "trade_ref": t.trade_ref, "breaks": b,
            "same_hash": their_hash == _hexb(trade_hash_of(shared))}


# ── Signing wallet registration ──────────────────────────────────────────────

@router.get("/signer")
def signer(db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    me, firm = chat._my_firm(db, user)
    leis = db.query(FirmLei).filter(FirmLei.firm_id == firm.id).all()
    return {"firm": firm.name, "can_register": me.role == "ADMIN",
            "leis": [{"lei": l.lei, "signing_address": l.signing_address,
                      "set_at": l.signer_set_at.isoformat() if l.signer_set_at else None} for l in leis]}


class ChallengeBody(BaseModel):
    address: str


def _challenge_text(firm: Firm, leis: list[str], address: str, ts: int) -> str:
    return (f"{CHALLENGE_PREFIX}\n\nFirm: {firm.name}\nLEI: {', '.join(leis)}\n"
            f"Address: {address}\nIssued: {ts}\n\n"
            "Signing this proves you control this wallet. It does not move funds or cost gas.")


@router.post("/signer/challenge")
def signer_challenge(body: ChallengeBody, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    me, firm = chat._my_firm(db, user)
    if me.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Only a firm admin can register the signing wallet.")
    if not is_address(body.address):
        raise HTTPException(status_code=422, detail="Not an Ethereum address.")
    leis = sorted(l.lei for l in db.query(FirmLei).filter(FirmLei.firm_id == firm.id))
    if not leis:
        raise HTTPException(status_code=422, detail="Your firm hasn't claimed an LEI yet.")
    ts = int(datetime.now(timezone.utc).timestamp())
    return {"message": _challenge_text(firm, leis, to_checksum_address(body.address), ts)}


class RegisterBody(BaseModel):
    address: str
    message: str = Field(max_length=2000)
    signature: str


@router.post("/signer")
def register_signer(body: RegisterBody, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    me, firm = chat._my_firm(db, user)
    if me.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Only a firm admin can register the signing wallet.")
    if not is_address(body.address):
        raise HTTPException(status_code=422, detail="Not an Ethereum address.")
    address = to_checksum_address(body.address)
    leis = sorted(l.lei for l in db.query(FirmLei).filter(FirmLei.firm_id == firm.id))
    # The message must be the one we'd issue for this firm and address, recently.
    try:
        ts = int(body.message.rsplit("Issued: ", 1)[1].split("\n", 1)[0])
    except (IndexError, ValueError):
        raise HTTPException(status_code=422, detail="That isn't a Rijeka registration challenge.")
    if body.message != _challenge_text(firm, leis, address, ts):
        raise HTTPException(status_code=422, detail="The challenge doesn't match this firm and address. Request a new one.")
    if abs(datetime.now(timezone.utc).timestamp() - ts) > CHALLENGE_TTL_S:
        raise HTTPException(status_code=422, detail="The challenge expired. Request a new one.")
    try:
        recovered = Account.recover_message(encode_defunct(text=body.message), signature=body.signature)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Signature could not be recovered: {e}")
    if recovered.lower() != address.lower():
        raise HTTPException(status_code=422, detail=f"Signed by {recovered}, not {address}.")
    now = datetime.now(timezone.utc)
    for l in db.query(FirmLei).filter(FirmLei.firm_id == firm.id):
        l.signing_address, l.signer_set_at, l.signer_set_by = address, now, me.user_id
    db.commit()
    return {"address": address, "leis": leis}


# ── Sharing ──────────────────────────────────────────────────────────────────

def _shareable(db: Session, room: ChatRoom, me: FirmMember) -> tuple[Optional[Firm], list[Trade]]:
    """The other firm, and my trades with it, if this room is exactly my firm + one other."""
    firms = _room_firm_ids(db, room.id)
    others = firms - {me.firm_id}
    if room.kind == "SUPPORT" or len(others) != 1 or me.firm_id not in firms:
        return None, []
    other = db.get(Firm, next(iter(others)))
    if other.kind == "PLATFORM":
        return None, []
    other_leis = {l.lei for l in db.query(FirmLei).filter(FirmLei.firm_id == other.id)}
    trades = [t for t in db.query(Trade).filter(Trade.user_id == me.user_id, Trade.status != "CANCELLED")
                             .order_by(Trade.created_at.desc()).all()
              if _cp_lei(db, t) in other_leis]
    return other, trades


@router.get("/rooms/{room_id}/shareable-trades")
def shareable_trades(room_id: str, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    me, _ = chat._my_firm(db, user)
    room, _ = chat._room_for(db, room_id, me, ("JOINED",))
    other, trades = _shareable(db, room, me)
    if other is None:
        raise HTTPException(status_code=422,
            detail="Trades can be shared only in a room whose people are from your firm and that trade's counterparty.")
    return {"counterparty": other.name, "trades": [
        {"id": str(t.id), "trade_ref": t.trade_ref, "status": t.status, "instrument": t.instrument_type,
         "notional": float(t.notional) if t.notional is not None else None, "ccy": t.notional_ccy,
         "maturity_date": t.maturity_date.isoformat() if t.maturity_date else None}
        for t in trades]}


class ShareBody(BaseModel):
    trade_id: str


def _signed_version(db: Session, trade: Trade) -> Optional[int]:
    """The version a confirmed trade was signed under, or None for one not yet confirmed (signed under today's)."""
    ev = _latest_confirmed_event(db, trade.id)
    att = (ev.payload or {}).get("attestation") if ev else None
    return attested_version(att) if att else None


def _existing_card(db: Session, room_id, trade_id) -> Optional[ChatMessage]:
    return (db.query(ChatMessage)
              .filter(ChatMessage.room_id == room_id, ChatMessage.card["type"].astext == "trade",
                      ChatMessage.card["trade_id"].astext == str(trade_id))
              .order_by(ChatMessage.created_at).first())


def _post_card(db: Session, room: ChatRoom, me: FirmMember, my_firm: Firm, other: Firm, trade: Trade) -> tuple[ChatMessage, bool]:
    """Post the trade's card in this room, once. Returns (message, already_there)."""
    existing = _existing_card(db, room.id, trade.id)
    if existing is not None:
        return existing, True
    # The v2 record is keyed by the UTI: assign it now, before anyone sees a
    # hash, so the hash they review is the one they will sign.
    ensure_uti(db, trade)
    parts = trade_parts(db, trade)
    # a trade already confirmed is shared as it was signed: its record under the version of its attestation
    payload, h = _canonical_for(db, trade, _signed_version(db, trade), parts=parts)
    card = {
        "type": "trade", "trade_id": str(trade.id), "trade_ref": trade.trade_ref,
        "booker_firm_id": str(my_firm.id), "booker_firm": my_firm.name,
        "cp_firm_id": str(other.id), "cp_firm": other.name,
        "trade_hash": _hexb(h), "schema_version": payload["schema_version"], "uti": trade.uti,
        "status_at_share": trade.status,
        "summary": summarise(payload, parts[0].lei, _party_names(parts)),
        # ^ booker's side; each viewer gets their own via GET /cards/{id}
    }
    names = chat._names(db, [me.user_id])
    msg = chat._post(db, room, kind="USER", name=names[me.user_id], firm=my_firm, user_id=me.user_id,
                     body=f"Shared {trade.trade_ref} for confirmation.", card=card)
    chat._mark_read(db, room.id, me.user_id)
    db.commit()
    return msg, False


@router.post("/rooms/{room_id}/trades", status_code=201)
def share_trade(room_id: str, body: ShareBody, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    me, my_firm = chat._my_firm(db, user)
    room, _ = chat._room_for(db, room_id, me, ("JOINED",))
    other, trades = _shareable(db, room, me)
    trade = next((t for t in trades if str(t.id) == body.trade_id), None)
    if other is None or trade is None:
        raise HTTPException(status_code=404, detail="That trade can't be shared in this room.")
    msg, already = _post_card(db, room, me, my_firm, other, trade)
    return {"message": chat._serialize_msg(msg), "already_shared": already}


# ── From the trade window ───────────────────────────────────────────────────

def _my_trade(db: Session, trade_id: str, me: FirmMember) -> Trade:
    try:
        tid = uuid.UUID(trade_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trade not found")
    trade = db.query(Trade).filter(Trade.id == tid, Trade.user_id == me.user_id).first()
    if trade is None:
        raise HTTPException(status_code=404, detail="Trade not found")
    return trade


def _cp_people(db: Session, firm: Firm) -> list[FirmMember]:
    return db.query(FirmMember).filter(FirmMember.firm_id == firm.id, FirmMember.role != "COMPLIANCE").all()


def _pair_rooms(db: Session, me: FirmMember, other: Firm) -> list[ChatRoom]:
    """Your rooms whose people are exactly your firm and this one, most recent activity first."""
    mine = [m.room_id for m in db.query(ChatRoomMember).filter(
        ChatRoomMember.user_id == me.user_id, ChatRoomMember.status == "JOINED")]
    rooms = [r for r in db.query(ChatRoom).filter(ChatRoom.id.in_(mine), ChatRoom.kind != "SUPPORT").all()
             if _room_firm_ids(db, r.id) == {me.firm_id, other.id}] if mine else []
    return sorted(rooms, key=lambda r: r.last_message_at or r.created_at, reverse=True)


def _room_title(db: Session, room: ChatRoom, other: Firm) -> str:
    return room.name or other.name


@router.get("/trades/{trade_id}/send-status")
def send_status(trade_id: str, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    me, my_firm = chat._my_firm(db, user)
    trade = _my_trade(db, trade_id, me)
    lei = _cp_lei(db, trade)
    other = _firm_of_lei(db, lei)
    people = _cp_people(db, other) if other else []
    sent = []
    for room in (_pair_rooms(db, me, other) if other else []):
        m = _existing_card(db, room.id, trade.id)
        if m is not None:
            sent.append({"room_id": str(room.id), "message_id": str(m.id), "room_title": _room_title(db, room, other)})
    reason = None
    if trade.status != "PENDING":
        reason = f"{trade.trade_ref} is {trade.status}."
    elif other is None:
        reason = "This counterparty isn't on Rijeka yet."
    elif not people:
        reason = f"Nobody from {other.name} is on Rijeka yet."
    return {
        "trade_id": str(trade.id), "trade_ref": trade.trade_ref, "status": trade.status,
        "counterparty": {"name": other.name if other else None, "lei": lei, "on_network": bool(people),
                         "has_signer": bool(registered_signer(db, lei))},
        "sent": sent, "can_send": reason is None, "reason": reason,
    }


@router.post("/trades/{trade_id}/send", status_code=201)
def send_trade(trade_id: str, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    """
    Send a pending trade to its counterparty for countersignature: into your
    most recent room with exactly that firm, or a new one (a direct chat when
    they have one person on Rijeka, a group otherwise). Posts the card once;
    sending again returns the card already there.
    """
    me, my_firm = chat._my_firm(db, user)
    if me.role == "COMPLIANCE":
        raise HTTPException(status_code=403, detail="Compliance observes chats; it doesn't send trades.")
    trade = _my_trade(db, trade_id, me)
    st = send_status(trade_id, db=db, user=user)
    if not st["can_send"]:
        raise HTTPException(status_code=409, detail=st["reason"])
    other = _firm_of_lei(db, st["counterparty"]["lei"])

    rooms = _pair_rooms(db, me, other)
    room = next((r for r in rooms if _existing_card(db, r.id, trade.id) is not None), None) or (rooms[0] if rooms else None)
    created = False
    if room is None:
        people = _cp_people(db, other)
        if len(people) == 1:
            rid = chat.open_direct(chat.OpenDirect(user_id=str(people[0].user_id)), db=db, user=user)["id"]
        else:
            rid = chat.open_group(chat.OpenGroup(name=f"{my_firm.name} / {other.name}",
                                                 member_ids=[str(p.user_id) for p in people]), db=db, user=user)["id"]
        room, created = db.get(ChatRoom, uuid.UUID(rid)), True
    msg, already = _post_card(db, room, me, my_firm, other, trade)
    return {"room_id": str(room.id), "message_id": str(msg.id), "room_title": _room_title(db, room, other),
            "already_sent": already, "created_room": created}


# ── The counterparty's own booking ───────────────────────────────────────────
#
# When the counterparty countersigns, the trade is theirs too. Their side is
# booked into the signer's own book: the same UTI and terms, every direction
# mirrored, and CONFIRMED with the same attestation. Under canonical v2 their
# booking is the same record, so it must hash to exactly what was anchored;
# if it does not, nothing is saved.

_FLIP = {"PAY": "RECEIVE", "RECEIVE": "PAY", "BUY": "SELL", "SELL": "BUY", "LONG": "SHORT", "SHORT": "LONG"}


def _mirror_terms(v):
    """The booker's-view terms blob, from the other side: flip every *direction value."""
    if isinstance(v, dict):
        return {k: (_FLIP.get(str(x).upper(), x) if "direction" in k.lower() and isinstance(x, str) else _mirror_terms(x))
                for k, x in v.items()}
    if isinstance(v, list):
        return [_mirror_terms(x) for x in v]
    return v


def _mirror_option_terms(terms: dict, itype: str) -> dict:
    """An option on a rate, from the other side. `side` (BUY or SELL of the option) is the term that turns: the
    counterparty of a sold option bought it. Until 0.61.0 it was copied as booked, so both books held the same side
    and the counterparty's valued the option with the booker's sign. A swaption's PAY or RECEIVE is the right the
    option gives its holder (terms.is_payer), the same from both sides: it does not turn."""
    out = dict(terms) if itype == "IR_SWAPTION" else _mirror_terms(terms)
    out["side"] = _FLIP.get(str(terms.get("side") or "BUY").upper(), "SELL")
    out.pop("exercise", None)                # what the booker recorded at its expiry is the booker's word, not a term (settlement/exercise.py)
    return out


def _mirror_leg(l: TradeLeg, flip: bool = True) -> LegInput:
    data = {f: getattr(l, f) for f in LegInput.model_fields if hasattr(l, f)}
    if not flip:          # a swaption's legs under record v3: the swap delivered, read from the holder's right on both sides
        data["terms"] = dict(l.terms or {})
        return LegInput(**{k: v for k, v in data.items() if v is not None or k in ("embedded_options",)})
    data["direction"] = _FLIP[str(l.direction).upper()]
    data["embedded_options"] = [dict(o, direction=_FLIP.get(str(o.get("direction")).upper(), o.get("direction")))
                                for o in (l.embedded_options or [])]
    terms = dict(l.terms or {})
    if terms.get("custom_cashflows"):   # signed from the booker's side: negative = the booker pays
        terms["custom_cashflows"] = [dict(c, amount=-(c.get("amount") or 0)) for c in terms["custom_cashflows"]]
    data["terms"] = terms
    return LegInput(**{k: v for k, v in data.items() if v is not None or k in ("embedded_options",)})


def _entity(db: Session, user_id, template: LegalEntity, own: bool) -> LegalEntity:
    """The signer's record of an entity, by LEI; created from the booker's record of it when missing."""
    le = db.query(LegalEntity).filter(LegalEntity.user_id == user_id, LegalEntity.lei == template.lei).first()
    if le is None:
        # Every column is set explicitly: the ORM sends NULL for unset ones, which
        # would override the DB defaults and trip NOT NULL.
        le = LegalEntity(id=uuid.uuid4(), lei=template.lei, name=template.name,
                         short_name=template.short_name or template.name,
                         home_currency=template.home_currency or "USD", jurisdiction=template.jurisdiction or "",
                         regulatory_regime=template.regulatory_regime,
                         im_threshold_m=template.im_threshold_m, ois_curve_id=template.ois_curve_id,
                         is_own_entity=own, is_active=True, user_id=user_id, created_by=user_id)
        db.add(le); db.flush()
    return le


def _counterparty(db: Session, user_id, le: LegalEntity, template: Counterparty) -> Counterparty:
    cp = db.query(Counterparty).filter(Counterparty.user_id == user_id, Counterparty.legal_entity_id == le.id).first()
    if cp is None:
        # CSA terms are bilateral: the booker's record of them is the signer's too.
        cp = Counterparty(id=uuid.uuid4(), legal_entity_id=le.id, name=le.name, is_active=True,
                          isda_agreement=template.isda_agreement, csa_type=template.csa_type,
                          csa_currency=template.csa_currency, csa_threshold_m=template.csa_threshold_m,
                          csa_mta_k=template.csa_mta_k, discount_curve_id=template.discount_curve_id,
                          im_model="MODEL" if (template.im_model or OLD_IM_DEFAULT) == OLD_IM_DEFAULT else template.im_model, user_id=user_id, created_by=user_id)
        db.add(cp); db.flush()
    return cp


def own_booking(db: Session, uti: Optional[str], user_id) -> Optional[Trade]:
    """The signer's own booking of this trade, if any (same UTI, their book)."""
    if not uti:
        return None
    return db.query(Trade).filter(Trade.user_id == user_id, Trade.uti == uti, Trade.status != "CANCELLED").first()


def their_refs(db: Session, user_id) -> dict:
    """
    {trade id: the counterparty's own booking of it}, for this user's trades.
    Both bookings carry the same UTI; theirs is the one owned by someone in the
    firm that holds the trade's counterparty LEI (never a colleague's copy).
    """
    mine = {t.uti: t for t in db.query(Trade).filter(
        Trade.user_id == user_id, Trade.uti.isnot(None), Trade.status != "CANCELLED")}
    if not mine:
        return {}
    my_firm = _firm_of_user(db, user_id)
    out = {}
    for o in db.query(Trade).filter(Trade.uti.in_(mine), Trade.user_id != user_id, Trade.status != "CANCELLED"):
        t = mine[o.uti]
        cp_firm = _firm_of_lei(db, _cp_lei(db, t))
        if cp_firm is None or (my_firm is not None and cp_firm.id == my_firm.id):
            continue
        if db.query(FirmMember).filter(FirmMember.firm_id == cp_firm.id, FirmMember.user_id == o.user_id).first():
            out[str(t.id)] = {"trade_ref": o.trade_ref, "firm": cp_firm.name}
    return out


def _booking_out(t: Trade, how: str, note: Optional[str] = None) -> dict:
    """how: BOOKED (new), LINKED (their earlier booking took the UTI), EXISTING (already there)."""
    return {"trade_id": str(t.id), "trade_ref": t.trade_ref, "status": t.status, "how": how, "note": note}


def _link_candidate(db: Session, source: Trade, signer: FirmMember, att: Optional[dict] = None):
    """The signer's own earlier booking of this trade, (trade, breaks), matched on terms; or None."""
    shared, _ = _canonical_for(db, source, attested_version(att) if att else None)
    best = _best_own_booking(db, shared, db.get(Firm, signer.firm_id), _firm_of_user(db, source.user_id))
    # Only the signer's own: a colleague's booking stays theirs to link.
    return (best[0], best[1]) if best and best[0].user_id == signer.user_id else None


def _link_booking(db: Session, t: Trade, source: Trade, att: dict) -> Trade:
    """Their own booking takes the shared UTI and is CONFIRMED, if it then hashes to the confirmed record."""
    if t.status != "PENDING":
        raise HTTPException(status_code=409, detail=(f"Your booking {t.trade_ref} matches this trade but is already "
                            f"{t.status}, so it wasn't linked automatically."))
    try:
        t.uti = source.uti
        db.flush()
        _, h = _canonical_for(db, t, attested_version(att))      # as the confirmation was signed
        if _hexb(h) != att.get("trade_hash"):
            raise HTTPException(status_code=409, detail=(f"Your booking {t.trade_ref} would not hash to the confirmed "
                                "record, so it was not linked."))
        _apply_lifecycle_transition(
            db=db, user_id=t.user_id, trade=t, event_type="CONFIRMED", new_status="CONFIRMED",
            payload={"attestation": att, "booked_from": {"channel": "countersignature", "linked": True,
                                                         "counterparty_trade_ref": source.trade_ref}},
            idempotency_key=None, confirmation_hash=att.get("trade_hash"), counterparty_confirmed=True,
        )   # commits the UTI and the CONFIRMED event together
        return t
    except Exception:
        db.rollback()
        raise


def book_mirror(db: Session, source: Trade, signer: FirmMember) -> dict:
    """
    The counterparty's side of a confirmed v2 trade, CONFIRMED in the signer's book.
    If they had already booked it themselves and it agrees on every term, that
    booking takes the shared UTI; otherwise a new one is booked.
    """
    ev = _latest_confirmed_event(db, source.id)
    att = (ev.payload or {}).get("attestation") if ev else None
    if not att:
        raise HTTPException(status_code=409, detail=f"{source.trade_ref} isn't confirmed on-chain yet.")
    if attested_version(att) < 2:
        raise HTTPException(status_code=409, detail=(f"{source.trade_ref} was confirmed under record v1, which your own "
                            "booking can't reproduce. Book it manually; later trades book automatically."))
    existing = own_booking(db, source.uti, signer.user_id)
    if existing is not None:
        return _booking_out(existing, "EXISTING")

    note = None
    found = _link_candidate(db, source, signer, att)
    if found and not found[1]:
        return _booking_out(_link_booking(db, found[0], source, att), "LINKED")
    if found:
        note = (f"You also have {found[0].trade_ref}, which looks like this trade but differs in "
                f"{len(found[1])} field(s): check it isn't a duplicate.")

    own, cp, cp_id, legs = trade_parts(db, source)
    itype = str(source.instrument_type or "").upper()
    try:
        # the booker's own record of the counterparty, and nothing of another account's: the page can write a link
        # to any entity's id, and its LEI and name are copied into the signer's book below
        from api.routes.legal_entities import LEI_RE
        cp_le = (db.query(LegalEntity).filter(LegalEntity.id == cp.legal_entity_id, LegalEntity.user_id == cp.user_id).first()
                 if cp.legal_entity_id else None)
        if cp_le is None or not cp_le.lei:
            raise HTTPException(status_code=422, detail="The trade's counterparty has no legal entity with an LEI.")
        if not LEI_RE.fullmatch(str(cp_le.lei)):
            raise HTTPException(status_code=422, detail="The LEI of the trade's counterparty is not an LEI (20 capital letters and digits).")
        mine = _entity(db, signer.user_id, cp_le, own=True)       # the signer's firm, from the booker's record of it
        theirs = _entity(db, signer.user_id, own, own=False)      # the booker's firm
        their_cp = _counterparty(db, signer.user_id, theirs, cp)
        body = BookingRequest(
            asset_class=source.asset_class, instrument_type=source.instrument_type, structure=source.structure,
            store=source.store or "WORKING", own_legal_entity_id=str(mine.id), counterparty_id=str(their_cp.id),
            notional=source.notional, notional_ccy=source.notional_ccy, trade_date=source.trade_date,
            effective_date=source.effective_date, maturity_date=source.maturity_date,
            terms=(_mirror_option_terms(source.terms or {}, itype) if itype in RATES_OPTIONS else _mirror_terms(source.terms or {})),
            discount_curve_id=source.discount_curve_id,
            forecast_curve_id=source.forecast_curve_id,
            # a swaption signed under record v3 keeps its legs as booked (the record names each leg's payer from the
            # option); one signed under v2 has them turned, as v2 read each leg's payer from its direction
            legs=[_mirror_leg(l, flip=not (itype == "IR_SWAPTION" and attested_version(att) >= 3))
                  for l in sorted(legs, key=lambda l: l.leg_seq or 0)],
        )
        res = book_trade(db, signer.user_id, body, commit=False, uti=source.uti)
        mirror = db.get(Trade, uuid.UUID(res["trade"]["id"]))
        _, h = _canonical_for(db, mirror, attested_version(att))      # as the confirmation was signed
        if _hexb(h) != att.get("trade_hash"):
            raise HTTPException(status_code=409, detail="Your booking would not hash to the confirmed record, so it was not saved.")
        _apply_lifecycle_transition(
            db=db, user_id=signer.user_id, trade=mirror, event_type="CONFIRMED", new_status="CONFIRMED",
            payload={"attestation": att, "booked_from": {"channel": "countersignature", "counterparty_trade_ref": source.trade_ref}},
            idempotency_key=None, confirmation_hash=att.get("trade_hash"), counterparty_confirmed=True,
        )   # commits the booking and its CONFIRMED event together
        return _booking_out(mirror, "BOOKED", note)
    except Exception:
        db.rollback()
        raise


# ── Card state and countersign ───────────────────────────────────────────────

def _card_context(db: Session, message_id: str, user: dict):
    me, my_firm = chat._my_firm(db, user)
    try:
        mid = uuid.UUID(message_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Card not found")
    msg = db.get(ChatMessage, mid)
    if msg is None or not msg.card or msg.card.get("type") != "trade":
        raise HTTPException(status_code=404, detail="Card not found")
    room, access = chat._room_for(db, str(msg.room_id), me, ("JOINED", "OBSERVER"))
    card = msg.card
    side = ("BOOKER" if str(my_firm.id) == card["booker_firm_id"]
            else "COUNTERPARTY" if str(my_firm.id) == card["cp_firm_id"] else None)
    if side is None:
        raise HTTPException(status_code=403, detail="Only the two parties to this trade can see its details.")
    trade = db.get(Trade, uuid.UUID(card["trade_id"]))
    if trade is None:
        raise HTTPException(status_code=404, detail="The trade behind this card no longer exists.")
    return me, my_firm, room, access, msg, card, side, trade


@router.get("/cards/{message_id}")
def card_state(message_id: str, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    me, my_firm, room, access, msg, card, side, trade = _card_context(db, message_id, user)
    if trade.status == "PENDING" and not trade.uti:
        # A card shared before schema v2: give the trade its UTI now, once, so the
        # hash shown here is the one countersigning will check.
        ensure_uti(db, trade)
        db.commit()
    parts = trade_parts(db, trade)          # parties + legs, once for this whole request
    ev = _latest_confirmed_event(db, trade.id)
    att = (ev.payload or {}).get("attestation") if ev else None
    # a confirmed trade is read as it was signed (its attestation's version); a pending one as it will be signed
    payload, h = _canonical_for(db, trade, attested_version(att) if att else None, parts=parts)
    current = _hexb(h)
    card_version = card.get("schema_version", 1)
    if card_version == payload["schema_version"]:
        then = current
    elif card_version == 1:
        # v1 cards predate UTIs: the record was hashed with uti = null, so compare that way.
        saved, trade.uti = trade.uti, None
        try:
            then = _hexb(_canonical_for(db, trade, card_version, parts=parts)[1])
        finally:
            trade.uti = saved
    else:
        # shared under another version than a new record of this trade is signed under today (an option on a rate
        # shared before v3): compared under the card's own version, with the UTI it was hashed with
        then = _hexb(_canonical_for(db, trade, card_version, parts=parts)[1])
    names = _party_names(parts)
    cp_lei = parts[2].get("lei")
    viewer_lei = parts[0].lei if side == "BOOKER" else cp_lei
    out = {
        "trade_ref": trade.trade_ref, "side": side, "status": trade.status,
        "booker_firm": card["booker_firm"], "cp_firm": card["cp_firm"],
        "shared_hash": card["trade_hash"], "current_hash": current, "schema_version": payload["schema_version"],
        # compared under the schema the card was shared with, so a schema upgrade alone isn't a "change"
        "changed_since_shared": then != card["trade_hash"],
        "summary": summarise(payload, viewer_lei, names),
        "can_act": access == "JOINED",
    }
    if side == "COUNTERPARTY":
        mine = own_booking(db, trade.uti, me.user_id)
        out["your_booking"] = {"trade_id": str(mine.id), "trade_ref": mine.trade_ref, "status": mine.status} if mine else None
        out["can_book"] = bool(att) and attested_version(att) >= 2 and mine is None and access == "JOINED"
        if out["can_book"]:
            found = _link_candidate(db, trade, me, att)
            out["will_link"] = found[0].trade_ref if found and not found[1] and found[0].status == "PENDING" else None
        if att and attested_version(att) < 2 and mine is None:
            out["book_note"] = "Confirmed under record v1, before bookings could be created from a confirmation; book it manually."
    if att:
        a = att.get("anchor") or {}
        out["confirmation"] = {"trade_hash": att.get("trade_hash"), "chain_id": a.get("chain_id"),
                               "block_number": a.get("block_number"), "tx_hash": a.get("tx_hash"),
                               "explorer_tx": a.get("explorer_tx"), "anchored": a.get("anchored"),
                               "bilateral": att.get("bilateral", False)}
    if side == "COUNTERPARTY" and trade.status == "PENDING":
        cp_firm = db.get(Firm, uuid.UUID(card["cp_firm_id"]))
        booker_firm = db.get(Firm, uuid.UUID(card["booker_firm_id"]))
        out["match"] = _match_in_book(db, payload, cp_firm, booker_firm)
        reg = registered_signer(db, cp_lei)
        out["signing"] = {"lei": cp_lei, "registered_address": reg.address if reg else None,
                          "can_register": me.role == "ADMIN"}
        if reg:
            k_own, k_cp, own_id, cp_id = _resolve_parties(db, trade, parts)
            be, chain_id, registry = _eip712_ctx()
            td_cp = confirmation_typed_data(chain_id, registry, h, k_own.address)
            td_own = confirmation_typed_data(chain_id, registry, h, k_cp.address)
            out["signing"].update({
                "chain_id": chain_id,
                # eth_signTypedData_v4 wants bytes32 as hex.
                "typed_data": {**td_cp, "message": {**td_cp["message"], "tradeHash": current}},
                "digest": _hexb(eip712_digest(td_cp)),
                # The same request the command-line tool reads (chain/tools/countersign.py).
                "request": {
                    "format": "rijeka-confirmation-request", "format_version": 1,
                    "trade_ref": trade.trade_ref, "trade_id": str(trade.id),
                    "canonical": payload, "trade_hash": current,
                    "eip712": {"name": "Rijeka Trade Confirmation", "version": "1",
                               "chain_id": chain_id, "verifying_contract": registry},
                    "from": {"lei": k_own.lei, "name": own_id.get("name"), "address": k_own.address,
                             "signature": _hexb(sign(td_own, k_own.private_key))},
                    "to": {"lei": k_cp.lei, "name": cp_id.get("name"), "address": k_cp.address,
                           "digest_to_sign": _hexb(eip712_digest(td_cp)), "can_sign_locally": False},
                },
            })
    return out


class CountersignBody(BaseModel):
    address: str
    signature: str
    trade_hash: str
    book_mirror: bool = True   # also book the trade into the signer's own blotter


@router.post("/cards/{message_id}/countersign", status_code=201)
def card_countersign(message_id: str, body: CountersignBody, db: Session = Depends(get_db),
                     user: dict = Depends(verify_token)):
    me, my_firm, room, access, msg, card, side, trade = _card_context(db, message_id, user)
    if side != "COUNTERPARTY" or access != "JOINED":
        raise HTTPException(status_code=403, detail="Only the counterparty's people in this room can countersign.")
    if trade.status != "PENDING":
        raise HTTPException(status_code=409, detail=f"{trade.trade_ref} is {trade.status}, not awaiting confirmation.")
    if registered_signer(db, _cp_lei(db, trade)) is None:
        raise HTTPException(status_code=409, detail="Your firm hasn't registered a signing wallet yet.")
    countersign_trade(db, trade, body.address, body.signature, expected_hash=body.trade_hash,
                      note={"channel": "chat", "room_id": str(room.id), "user_id": str(me.user_id)},
                      charge_user=me.user_id)          # the signer pays the relayer budget, not the booker

    # countersign_trade committed the CONFIRMED event; tell the room.
    db.expire_all()
    ev = _latest_confirmed_event(db, trade.id)
    a = ((ev.payload or {}).get("attestation") or {}).get("anchor") or {}
    room = db.get(ChatRoom, room.id)
    where = (f"block {a.get('block_number'):,}" if a.get("block_number") else "the registry")
    names = chat._names(db, [me.user_id])
    chat._post(db, room, kind="SYSTEM", name="Rijeka",
               body=f"✓ {trade.trade_ref} confirmed on-chain — countersigned by {names[me.user_id]} · "
                    f"{my_firm.name}, anchored at {where}.",
               card={"type": "trade_event", "trade_id": str(trade.id), "status": "CONFIRMED",
                     "card_message_id": str(msg.id), "explorer_tx": a.get("explorer_tx")})
    db.commit()
    out = {"status": "CONFIRMED", "block_number": a.get("block_number"), "explorer_tx": a.get("explorer_tx")}

    # Their own booking is private to them: it is not announced in the room. The
    # confirmation is already anchored, so a failure here does not undo it; they
    # can book it from the card afterwards.
    if body.book_mirror:
        try:
            out["your_booking"] = book_mirror(db, db.get(Trade, trade.id), me)
        except HTTPException as e:
            out["booking_error"] = e.detail
        except Exception as e:
            log.exception("booking the counterparty's side failed")
            out["booking_error"] = f"Couldn't book it in your blotter: {e}"
    return out


@router.post("/cards/{message_id}/book-mirror", status_code=201)
def card_book_mirror(message_id: str, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    """Book an already-confirmed trade into the counterparty's own blotter (e.g. signed without the option)."""
    me, my_firm, room, access, msg, card, side, trade = _card_context(db, message_id, user)
    if side != "COUNTERPARTY" or access != "JOINED":
        raise HTTPException(status_code=403, detail="Only the counterparty's people in this room can book their side.")
    return {"your_booking": book_mirror(db, trade, me)}
