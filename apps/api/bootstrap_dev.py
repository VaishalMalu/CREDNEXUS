    session.add_all(
        [
            LendingPolicyORM(
                policy_id="POL001",
                category="Cash Flow",
                applies_to="ALL",
                parameter="dscr_bank_verified",
                operator=">=",
                threshold="1.25",
                unit="x",
                severity="Soft flag",
                action_on_breach="Flag",
                rule_text="DSCR >= 1.25x",
                source_type="CI",
                effective_date="2025-04-01",
                is_active=True,
            ),
            LendingPolicyORM(
                policy_id="POL009",
                category="GST",
                applies_to="ALL",
                parameter="gst_revenue_concordance",
                operator=">=",
                threshold="1.25",
                unit="ratio",
                severity="High",
                action_on_breach="Review",
                rule_text="GST revenue concordance >= 1.25",
                source_type="CI",
                effective_date="2025-04-01",
                is_active=True,
            ),
        ]
    )
