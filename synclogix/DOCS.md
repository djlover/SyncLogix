# SyncLogix 0.5.1

Configure plc_path as the PLC IP or a pycomm3 route (e.g. 192.0.2.10/0; example only). Standard Forward Open (500 bytes) for legacy controllers. Configure an authenticated broker account. The gateway connects to PLC only on demand; first read loads the catalog and may take longer than subsequent reads. Configure init_program_tags=false if initial upload is too costly.

Subscribe to synclogix/response/# before publishing. Replace synclogix with configured base topic. QoS 1, retain false; unique id per request (letters, digits, underscore, hyphen, max 64). Never reuse an ID for an unrelated request.

| Request topic suffix | JSON |
|---|---|
| request/read | {"id":"r1","tag":"ExampleTag"} |
| request/read | {"id":"r2","tags":["ExampleTag","ExampleArray[0]"]} |
| request/tags | {"id":"r3","offset":0,"limit":100} |
| request/refresh | {"id":"r4"} |
| request/write | {"id":"r5"} (always rejected) |

Single response: id, operation, success, tag, value, type, quality, duration_ms, timestamp (UTC), error if applicable. Multi response: results array of per-tag objects, success true only if all succeed. Catalog is paginated. Automatic refresh on unknown root tag, throttled; explicit refresh also throttled. Array count syntax {N} limited to 100. Maximum 20 tags/request. Maximum payload 8 KiB, response 256 KiB, 32 queued requests, minimum interval 1 second. Requests older than 120 seconds in queue expire. Do not treat status as a heartbeat for the PLC; it reports last observed communication, which may be old. No background polling yet.

MQTT status topic: online/offline (retained; last will). Diagnostics topic: JSON, every 10 seconds, non-retained. Ingress provides live status, health and diagnostics JSON via relative links. For initial debug use the add-on Logs; tag values are not logged by default. Write is not implemented. Future versions will document subscriptions, Discovery and Node-RED.

Italiano: installa dal repository add-on, imposta IP PLC e credenziali MQTT, avvia manualmente. Sottoscrivi il topic di risposta prima di inviare la richiesta. Prova un solo TAG e confronta con Node-RED. Per il primo test attendi fino a 120 secondi per il caricamento catalogo. Non usare dati non aggiornati per funzioni di sicurezza.

## Web UI
Use Ingress from the HA sidebar. Read one tag per line, up to 20. Names are case-sensitive, including UDT members. Load catalog explicitly; search cached root names and click to copy into input. No periodic PLC reads. Web commands share the same bounded queue as MQTT. Diagnostics export omits last tag names and detailed error; review before sharing. Access via Supervisor Ingress only. No write operation.

Catalog now displays types and array dimensions, with expansion for scalar structures when metadata is available. Array indexing remains manual. Search is local to the current level. STRUCT includes UDTs and built-in structures. MQTT catalog response remains unchanged.

## Subscriptions (0.2.0)
Enable polling_enabled in add-on configuration and restart when ready. Add using request/subscribe with {"id":"req1","subscription_id":"temperature","tag":"Example.Value","interval_ms":5000,"publish_on_change":true,"heartbeat_seconds":30,"persist":true}. Response: response/req1; values: state/temperature, QoS 1, non-retained, timestamp and quality. Remove via request/unsubscribe with {"id":"req2","subscription_id":"temperature"}. List via request/list with {"id":"req3"}. If subscription_id omitted, id is used. Intervals best effort: manual requests take priority and can delay polling. Heartbeat means republication on polling opportunity, not independent PLC heartbeat. Consumers must expire stale values and check quality. Up to 32 subscriptions, 20 per batch, minimum interval 5000 ms, no background reads if disabled. /data/subscriptions.json persisted atomically. No automatic entity creation yet. Prior no-polling description applies to 0.1.x only.

## Home Assistant Discovery (0.4.0)
In the web subscription form enable Create entity, choose sensor or binary_sensor, name and optional device class/unit/state class. Use an existing scalar tag. For MQTT add discovery:{"enabled":true,"component":"sensor","name":"PLC Temperature","device_class":"temperature","unit_of_measurement":"°C","state_class":"measurement"} to subscribe. Binary sensors accept true/false or numeric 0/1 only. Invalid type or bad quality marks entity unavailable. Gateway status and state availability are both required; expire_after is 3 times max(interval,heartbeat)+10 seconds. Values non-retained, discovery retained. Enable polling separately. Edit with same subscription ID. Remove with unsubscribe while broker connected. Discovery deletion is best effort; if broker disconnects during removal, retained config may need manual cleanup. Keep discovery prefix, base topic and client ID unchanged to avoid orphan entities. MQTT broker ACL must allow discovery config publishing and HA status subscription. No safety-critical use. Web last values are observations, not live validity. Write remains unavailable. Node-RED subflows planned for 0.5.0.

# SyncLogix Read — Node-RED

Import nodered/synclogix-read.json from the editor menu. It uses standard nodes only. Open the subflow definition and configure the MQTT In and MQTT Out to use the same existing broker configuration, or configure the imported shared broker once (credentials not included). Default host core-mosquitto. Deploy. Drag SyncLogix Read from palette.

TAG nonempty: fixed tag. TAG empty: use msg.topic. Inject a message to trigger a fresh read. BASE_TOPIC defaults to synclogix, must match add-on. TIMEOUT_MS default 15000 (increase for first catalog upload). Output 1 original message with payload = native PLC value; synclogix metadata. Output 2 original message with payload null and synclogix.error. No retry. Max 16 outstanding per instance. Node status: green last successful read with value and latency; yellow waiting/reading; red on error/timeout/broker or gateway offline. Gateway heartbeat uses diagnostics every 10 seconds, stale after 35 seconds. Idle PLC status cannot be guaranteed; a read is needed. MQTT In subscribes to base/#; filter internal messages; shared broker config avoids additional broker connections. Use ACLs. Do not use for protective functions. Test against harmless tags before switching flows. Import and live Node-RED behavior not yet validated. This is the Read milestone; other subflows deferred.

# SyncLogix Node-RED palette 0.5.1

Install the .tgz from SyncLogix Web UI using Manage palette > Install > upload module, if enabled. Restart Node-RED if requested. If upload is disabled, use npm install /path/to/node-red-contrib-synclogix-0.5.1.tgz from the actual Node-RED user directory in its environment, or the add-on npm_packages option if supported. The package requires the mqtt npm dependency; internet access or a cached dependency is needed. No automatic install from SyncLogix.

Drag Read from SyncLogix category. Configure one shared SyncLogix MQTT broker with URL mqtt://core-mosquitto:1883 for HA Mosquitto, or your actual broker URL. Enter MQTT credentials. Use the same base topic as gateway. Wait for live diagnostics (every 10s). Fixed TAG or empty to use msg.topic. Output 1 value, output 2 error. Green last read, yellow waiting, red failure. No background PLC polling from node. Do not use for protective functions. Native module and upload workflow not yet validated on target Node-RED. Updates: upload newer .tgz, or reinstall with npm; keep same node types. No npm registry publication.

## 0.8.0 combined milestones
Palette Read, Multi Read, Subscribe, Status, Write. Write disabled by default; exact allowlist, scalar type precheck, explicit confirmation, five-second queue expiry, two-second rate limit, in-memory duplicate detection, no application retry. Broker ACL and trusted publishers required; never use for safety-critical or actuator tags during testing. A failed or timed-out write may have executed; independently verify. Diagnostic history: 1440 minute samples persisted, counters reset on restart. Backup exports subscriptions and non-secret settings; restore replaces subscriptions only, settings manually restored via HA configuration. Credentials and write permissions excluded. Discovery cleanup best effort. Node-RED Subscribe creates persistent gateway subscriptions on inject, unsubscribe explicitly; output includes acknowledgment and subsequent states. Multi Read accepts array in msg.payload or fixed comma-separated tags; partial failures go to error output. Status emits diagnostics and supports inject. Palette update manual, same broker config and Read node type. Hardware tests pending.
