# 4. Supabase is the database, reached only by the server

**Decision.** Negotiations are stored in Supabase Postgres: LangGraph checkpoints, plus one readable row each in `negotiations`. Every table has row level security and no policies.

**Why.** A saved negotiation holds your private limit, so the public Data API must see nothing. The browser talks only to our server.

**Cost.** Supabase does not run the Python agents, so the server still needs a host. Sign-in can be added later with Supabase Auth.
