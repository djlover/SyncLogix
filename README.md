# SyncLogix

MQTT / EtherNet/IP CIP gateway for Home Assistant and Node-RED.

**0.5.0 — experimental, read only.** Target: HA OS amd64, CompactLogix L35E firmware 17.12 (single and multiple REAL/UDT reads validated on hardware).

## Install
Add https://github.com/djlover/SyncLogix to the Home Assistant app/add-on store repositories (not HACS). Install SyncLogix. Set PLC path, MQTT broker and a dedicated MQTT username/password in Configuration. Keep protection enabled. Initially disable auto-update and auto-start. Start manually. Open Web UI or Logs.

This release builds locally from the Dockerfile; no prebuilt image is required. Back up HA and the VM before testing. No Home Assistant configuration/database mounts, privileged devices or Supervisor API access are needed.

## Test
Publish non-retained JSON to `synclogix/request/read`:
```json
{"id":"test_001","tag":"ExampleTag"}
```
Listen to `synclogix/response/test_001` first. Use a real, harmless existing tag. Compare with Node-RED. Read-only test; do not use for protective functions.

See [API](synclogix/DOCS.md), [roadmap](ROADMAP.md), [security](SECURITY.md). No PLC writes are implemented.

Persistent MQTT subscriptions available in 0.2.0; polling OFF by default. See DOCS.md.

0.4.0 combines Discovery and Web Control Center. See DOCS.md for setup and limitations.

Node-RED Read subflow: [guide](nodered/README.md).


## 0.8.0 combined milestones
Palette Read, Multi Read, Subscribe, Status, Write. Write disabled by default; exact allowlist, scalar type precheck, explicit confirmation, five-second queue expiry, two-second rate limit, in-memory duplicate detection, no application retry. Broker ACL and trusted publishers required; never use for safety-critical or actuator tags during testing. A failed or timed-out write may have executed; independently verify. Diagnostic history: 1440 minute samples persisted, counters reset on restart. Backup exports subscriptions and non-secret settings; restore replaces subscriptions only, settings manually restored via HA configuration. Credentials and write permissions excluded. Discovery cleanup best effort. Node-RED Subscribe creates persistent gateway subscriptions on inject, unsubscribe explicitly; output includes acknowledgment and subsequent states. Multi Read accepts array in msg.payload or fixed comma-separated tags; partial failures go to error output. Status emits diagnostics and supports inject. Palette update manual, same broker config and Read node type. Hardware tests pending.
