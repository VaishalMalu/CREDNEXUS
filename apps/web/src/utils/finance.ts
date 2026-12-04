export function calculateMonthlyEmi(
  principal: number,
  annualRatePct: number,
  months: number
): number {
  if (!principal || !months || months <= 0) return 0;
  const r = annualRatePct / 12 / 100;
  if (r <= 0) return principal / months;
  const factor = Math.pow(1 + r, months);
  return (principal * r * factor) / (factor - 1);
}
