# Architecture

The Flask application serves the responsive static client and REST API. SQLite stores users, deliveries, predictions and chat. A background simulator persists one delivery every three seconds. WebSocket clients replay events after their last sequence number, then poll for new events every 250 ms. Reconnection resumes from the last sequence.

JWT bearer tokens carry user identity and role; passwords are hashed. Predictions are locked against the current delivery count. Scores are calculated after six deliveries. Chat is validated and rate limited. The assistant currently returns deterministic match-data summaries, not an external LLM response.

For production, use a strong secret, TLS, persistent storage, a single worker, and additional authentication, moderation and operational hardening. The simulator cycles through successive innings rather than implementing full match rules.
