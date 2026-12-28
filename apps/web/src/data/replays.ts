import type { Replay } from '../lib/events';
import recorded from './replays.json';

/** Recorded from the real graph with the free test model: python -m parley.record */
export const replays = recorded as unknown as Record<'laptop' | 'rent' | 'freelance', Replay>;
