# Changelog

## 0.5.1
Native Node-RED palette Read and shared MQTT config node; versioned tgz built into add-on and served by Ingress; integrated installation guide. No automatic install, no new privileges. Hardware and Node-RED installation validation pending.


## 0.5.0
Node-RED Read subflow, fixed TAG or msg.topic, correlation, timeout, visual status, shared MQTT broker, error output, Ingress download. Other subflows deferred. No PLC driver changes or writes.


## 0.4.0
Combined 0.3/0.4 milestone: MQTT Discovery for sensors and binary sensors, availability and expiry, persistent discovery metadata, reannouncement on broker/HA reconnect, web subscription editing, catalog-to-subscription shortcut, live last observed values, expanded offline guide. Write remains unavailable. No PLC driver changes. Physical integration testing pending.


## 0.2.0
Persistent read subscriptions, batched polling, change/heartbeat publishing, Ingress management, MQTT subscribe/unsubscribe/list, polling OFF by default, 32 subscriptions max, minimum 5 seconds, non-retained state, original PLC icon. Hardware polling validation pending.


## 0.1.2
Typed catalog with structure names, array dimensions and expandable scalar structure members. Search by name/type at current level. Metadata only, no additional PLC reads. Existing MQTT protocol unchanged. Hardware metadata validation pending.


## 0.1.1
Ingress read tests (single/multiple), searchable cached top-level tag catalog, manual refresh, MQTT payload generator, detailed last read error, diagnostics export. Case-sensitive names intentionally retained. CIP driver unchanged. No writes or automatic polling. Web features pending hardware validation.


## 0.1.0
Experimental initial release: local build, read-only CIP, MQTT read/multi-read/catalog/refresh, bounded request queue, basic Ingress status and offline guide. No polling, Discovery, write or Node-RED subflows yet. Physical L35E compatibility and HA installation not validated.
