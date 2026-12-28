import type { Replay } from '../lib/events';
import recorded from './replays.json';

/** Recorded from the real graph: python -m parley.record (PARLEY_BRAINS=groq or claude for a real model). */
export const replays = recorded as unknown as Record<'laptop' | 'rent' | 'freelance', Replay>;
