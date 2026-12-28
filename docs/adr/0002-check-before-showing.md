# 2. Check before showing

**Decision.** A draft is emitted only after the Referee passes it: hard rules in code, then a judge. Model tokens are never streamed. The API streams only events that nodes publish, never graph state.

**Why.** A streamed token cannot be taken back, and graph state holds both sides' secrets.

**Cost.** Messages appear whole; the typing effect is animation.
