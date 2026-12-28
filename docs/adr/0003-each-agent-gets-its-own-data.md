# 3. Each agent gets only its own data

**Decision.** Every node declares an input schema, so LangGraph passes it only those state keys. The Opponent's node has no field for your mandate or research.

**Why.** Isolation by structure is testable; "please don't look" in a prompt is not.

**Cost.** More state types. All data still lives in one checkpoint, so the server is trusted with both sides.
