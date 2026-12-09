# Changelog

## 0.1.2
Typed catalog with structure names, array dimensions and expandable scalar structure members. Search by name/type at current level. Metadata only, no additional PLC reads. Existing MQTT protocol unchanged. Hardware metadata validation pending.


## 0.1.1
Ingress read tests (single/multiple), searchable cached top-level tag catalog, manual refresh, MQTT payload generator, detailed last read error, diagnostics export. Case-sensitive names intentionally retained. CIP driver unchanged. No writes or automatic polling. Web features pending hardware validation.


## 0.1.0
Experimental initial release: local build, read-only CIP, MQTT read/multi-read/catalog/refresh, bounded request queue, basic Ingress status and offline guide. No polling, Discovery, write or Node-RED subflows yet. Physical L35E compatibility and HA installation not validated.
