# Roadmap

- 0.1.x: read single/multiple, catalog, refresh, bounded queue, MQTT, basic Ingress diagnostics, hardware compatibility.
- 0.2.x: persistent subscriptions, batching, polling, stale data and heartbeat.
- 0.3.x: MQTT Discovery and availability.
- 0.4.x: full web UI, tag explorer, version-matched offline API guide, Italian/English.
- 0.5.x: importable Node-RED Read, Multi Read, Subscribe and Status subflows, shared broker, fixed/dynamic tag, value/error outputs, unique IDs and timeouts.
- 0.6.x: optional write disabled by default; configuration-only activation, explicit tag allowlist, type/range validation, deduplication, audit, no automatic retry of uncertain writes; Write subflow and guide. No mode or program changes.
- 0.7.x: diagnostics, bounded log history and stress testing.
- 0.8.x: backup/restore and migration tests.
- 1.0.0: stable after physical tests.

Persist future subscriptions in /data. Keep versioned source and eventually prebuilt images available for restore. Never commit private PLC tags, addresses or credentials.


## 0.8.0 combined milestones
Palette Read, Multi Read, Subscribe, Status, Write. Write disabled by default; exact allowlist, scalar type precheck, explicit confirmation, five-second queue expiry, two-second rate limit, in-memory duplicate detection, no application retry. Broker ACL and trusted publishers required; never use for safety-critical or actuator tags during testing. A failed or timed-out write may have executed; independently verify. Diagnostic history: 1440 minute samples persisted, counters reset on restart. Backup exports subscriptions and non-secret settings; restore replaces subscriptions only, settings manually restored via HA configuration. Credentials and write permissions excluded. Discovery cleanup best effort. Node-RED Subscribe creates persistent gateway subscriptions on inject, unsubscribe explicitly; output includes acknowledgment and subsequent states. Multi Read accepts array in msg.payload or fixed comma-separated tags; partial failures go to error output. Status emits diagnostics and supports inject. Palette update manual, same broker config and Read node type. Hardware tests pending.
