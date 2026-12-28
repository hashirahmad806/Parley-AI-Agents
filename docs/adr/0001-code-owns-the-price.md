# 1. Code owns the price range

**Decision.** Each turn, code computes the allowed price range from a concession curve. The model chooses a price inside it and writes the words. The limit is never part of a model's input.

**Why.** A model that knows your limit can leak it or overspend. A range computed in code cannot.

**Cost.** The model has less freedom; its judgement lives inside the range. In the last round the range's edge equals the limit.
