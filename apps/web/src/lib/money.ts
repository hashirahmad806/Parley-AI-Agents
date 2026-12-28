/** Whole cents to "$460" or "$46.50". */
export function money(cents: number, currency = '$'): string {
  const value = cents / 100;
  return currency + value.toLocaleString('en-US', { minimumFractionDigits: Number.isInteger(value) ? 0 : 2 });
}
