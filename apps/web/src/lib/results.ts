/** The measured numbers, written by `python -m parley.evals` (see the README). */
import data from '../data/results.json';

export const results = data;
export const measuredOn = new Date(data.measured).toLocaleDateString('en-GB', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
});
/** Made-up claims the Referee let through: shown, not hidden. */
export const missedClaims = Object.entries(data.claims.results)
  .filter(([, verdict]) => verdict.kind === 'invented' && !verdict.blocked)
  .map(([message]) => message);
