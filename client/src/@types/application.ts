export interface LoanProduct {
  product_code: string;
  product_name: string;
  description: string;
  min_amount_inr: number;
  max_amount_inr: number;
  min_tenure_months: number;
  max_tenure_months: number;
  base_interest_rate_pct: number;
  collateral_free_limit_inr: number;
}

export interface LoanApplicationSummary {
  case_id: string;
  borrower_id: string;
  business_name: string;
  sector: string;
  state: string;
  vintage_years: number;
  requested_amount_inr: number;
  requested_tenure_months: number;
  status: string;
  current_stage?: string;
  rework_loop_count?: number;
  application_date?: string;
}
