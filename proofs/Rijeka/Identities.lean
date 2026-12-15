/-
Identities the pricing engine must satisfy under the conditions each states, checked by Lean's kernel.

Each theorem is a statement of mathematics. It is not a statement about the engine's code: the code is tied to
it by a test that evaluates the same quantities (backend/evidence/checks.py, run by backend/tests/test_evidence_cards.py).
-/
import Mathlib

open Finset

namespace Rijeka

/-- One floating coupon, as the engine projects it on a single curve: the accrual `τ`, times the forward rate
`(P s / P e - 1) / τ` implied by the discount factors at the period's start and end, discounted from its end. -/
noncomputable def floatCoupon (τ Ps Pe : ℝ) : ℝ := τ * ((Ps / Pe - 1) / τ) * Pe

/-- A floating coupon is worth the fall in the discount factor over its period. -/
theorem floatCoupon_eq (τ Ps Pe : ℝ) (hτ : τ ≠ 0) (hPe : Pe ≠ 0) :
    floatCoupon τ Ps Pe = Ps - Pe := by
  unfold floatCoupon
  field_simp

/-- **A floating leg telescopes.** For `n` consecutive periods with discount factors `P 0, …, P n` at their
dates and any non-zero accruals, the leg is worth `P 0 - P n`: the accruals and the dates in between drop out. -/
theorem floatLeg_telescopes (P τ : ℕ → ℝ) (n : ℕ)
    (hτ : ∀ i, τ i ≠ 0) (hP : ∀ i, P i ≠ 0) :
    ∑ i ∈ range n, floatCoupon (τ i) (P i) (P (i + 1)) = P 0 - P n := by
  simp_rw [fun i => floatCoupon_eq (τ i) (P i) (P (i + 1)) (hτ i) (hP (i + 1))]
  rw [Finset.sum_range_sub']

/-- The annuity of a fixed leg: accruals discounted from each period's end. -/
noncomputable def annuity (P τ : ℕ → ℝ) (n : ℕ) : ℝ := ∑ i ∈ range n, τ i * P (i + 1)

/-- **The par rate.** At the fixed rate `(P 0 - P n) / annuity`, the fixed leg is worth exactly the floating
leg, so the swap is worth nothing. -/
theorem parSwap_is_worth_zero (P τ : ℕ → ℝ) (n : ℕ)
    (hτ : ∀ i, τ i ≠ 0) (hP : ∀ i, P i ≠ 0) (hA : annuity P τ n ≠ 0) :
    (∑ i ∈ range n, τ i * ((P 0 - P n) / annuity P τ n) * P (i + 1))
      - ∑ i ∈ range n, floatCoupon (τ i) (P i) (P (i + 1)) = 0 := by
  rw [floatLeg_telescopes P τ n hτ hP]
  have h : ∑ i ∈ range n, τ i * ((P 0 - P n) / annuity P τ n) * P (i + 1)
      = ((P 0 - P n) / annuity P τ n) * annuity P τ n := by
    unfold annuity
    rw [Finset.mul_sum]
    apply Finset.sum_congr rfl
    intro i _
    ring
  rw [h, div_mul_cancel₀ _ hA]
  ring

/-- **Netting never increases exposure.** The exposure of a netting set, the positive part of its trades'
values added together, is at most the sum of each trade's own exposure. -/
theorem netting_never_increases_exposure {ι : Type*} (s : Finset ι) (v : ι → ℝ) :
    max (∑ i ∈ s, v i) 0 ≤ ∑ i ∈ s, max (v i) 0 := by
  apply max_le
  · exact Finset.sum_le_sum fun i _ => le_max_left _ _
  · exact Finset.sum_nonneg fun i _ => le_max_right _ _

end Rijeka

#print axioms Rijeka.floatLeg_telescopes
#print axioms Rijeka.parSwap_is_worth_zero
#print axioms Rijeka.netting_never_increases_exposure
