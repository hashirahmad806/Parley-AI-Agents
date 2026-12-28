/** Whole cents to "$460", "$46.50" or "Rs 45,000". */
export function money(cents: number, currency = '$'): string {
  const value = cents / 100;
  const gap = /\p{L}$/u.test(currency) ? ' ' : '';
  const number = value.toLocaleString('en-US', { minimumFractionDigits: Number.isInteger(value) ? 0 : 2 });
  return currency + gap + number;
}
