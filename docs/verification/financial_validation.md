# CredNexus Financial & Policy Validation Report

## 1. Deterministic Financial Calculations Verified
- **EMI (`calculate_emi`)**: Verified reducing-balance EMI for `INR 1,000,000 @ 12% for 12m` (~INR 88,848.79), plus zero-principal, zero-tenure, and zero-interest boundary cases.
- **Amortization (`generate_repayment_schedule`)**: Fixed 6-paisa final-installment rounding residual so `closing_balance_inr == 0.0` on loan maturity.
- **Ratios (`compute_case_financial_metrics`)**: Verified `TOL/TNW` (`0.75`), `Current Ratio` (`1.67`), `Excess ITC %` (`0.20`), `GST Avg Delay Days` (`4.0`), `Collateral Coverage` (`1.25`), `DSCR`, and `FOIR`.
- **Scenario Stress Simulator (`simulate_financial_scenario`)**: Verified 25% cash-flow stress reduction (`80,000 -> 60,000`) and projected DSCR recalculation.
- **Fraud Detection (`investigate_transactions`)**: Verified 50% circular round-trip share detection (`T1 -> T2` within 1 day at 99% amount match).

## 2. Lending Policy Engine (33 Rules)
- Loaded all 33 rules directly from `dataset/crednexus_datasets/lending_policies.csv` in `test_all_33_lending_policies_from_dataset`.
- Verified `PASS`, `FAIL`, `NOT_APPLICABLE` (for non-matching risk-grade pricing rules `POL031–POL033`), and `DATA_MISSING` vs numeric `0` (`POL007` vs `POL008`).
