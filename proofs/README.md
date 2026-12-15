# Proofs

Identities the pricing engine relies on, stated and proved in [Lean 4](https://lean-lang.org) with Mathlib, and
checked by Lean's kernel. `docs/evidence_cards.md` says where they stand among the other kinds of evidence.

| Theorem | In words |
|---|---|
| `Rijeka.floatLeg_telescopes` | A floating leg projected and discounted on one curve is worth the first discount factor less the last. |
| `Rijeka.parSwap_is_worth_zero` | At the fixed rate that is that difference over the annuity, the swap is worth nothing. |
| `Rijeka.netting_never_increases_exposure` | The exposure of trades netted together is at most the sum of their separate exposures. |

**What a proof here is, and is not.** Each theorem is about the mathematics, for every number of periods, every
set of accruals and discount factors, every set of trade values. It is not about the engine's code. The code is
tied to it by a test that computes the same quantities with the engine and compares
(`backend/evidence/checks.py`, `backend/tests/test_proven_identities.py`): that tie is a test on chosen cases,
not a proof. The theorems are also textbook results; what is new is only that they are machine-checked and that
the engine is held to them.

The floating-leg theorem assumes what its statement says: one curve for projecting and discounting, each coupon
paid on the day its period ends, periods that follow one another without a gap. A leg with a payment lag, a
spread, another discount curve or a period under way is outside it.

## Check them

```bash
cd proofs
lake exe cache get      # Mathlib's prebuilt library, several GB
lake build              # compiles every proof; an error or a `sorry` fails it
```

`#print axioms` at the end of the file lists what each theorem rests on: Lean's three standard axioms and
nothing else.
