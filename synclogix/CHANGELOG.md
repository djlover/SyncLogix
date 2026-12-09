# Changelog

## 0.9.3 — Catalogo TAG
Solo rifinitura del catalogo dalla base 0.9.2: tabella compatta con intestazioni fisse, righe alternate, colonne Nome TAG, Tipo/struttura, Dimensioni e Azioni. Filtri indipendenti nelle intestazioni Nome e Tipo, attivabili con icona imbuto; ricerca combinata su tutta la cache del livello corrente prima della paginazione. Espansione UDT e pulsanti Seleziona/Monitora invariati. Nessuna modifica alle sottoscrizioni, dashboard, guida, driver o runtime palette.


## 0.9.2 — dashboard e guida
Dashboard raggruppata in Server/MQTT, PLC/EtherNet/IP, Home Assistant e Scrittura controllata, con colori e icone SVG locali. Stato PLC riferito all'ultima operazione; numero entità Discovery indica configurazioni, non disponibilità reale HA. La guida MQTT e le istruzioni Node-RED sono nella scheda Documentazione dell'add-on; nella web UI rimane il download della palette e gli helper operativi espandibili. Nessuna modifica al motore CIP, polling o runtime palette.


## 0.9.1 — interfaccia compatta
Sottoscrizioni in tabella ordinata per ID con filtro, una riga per elemento, orario locale HH:mm:ss e timestamp completo al passaggio del mouse, qualità dell'ultima lettura, pulsanti Modifica/Elimina affiancati. Su schermi stretti scorrimento orizzontale. Editor, helper MQTT, risposta JSON, guida dettagliata, registro errori e whitelist espandibili. Grafici affiancati quando lo spazio lo consente. Messaggi operativi vicino alle azioni. Nessuna modifica al motore CIP, polling, protezioni Write o runtime palette.


## 0.9.0 — candidata al collaudo
Advanced Diagnostics: selezione 1/6/12/24/168 ore, grafici locali canvas, min/media/max delle latenze campionate (non di tutte le operazioni), delta dei contatori con esclusione dei reset rilevati, CSV e JSON, ultimi errori della sessione (max 200, mostrati 30), whitelist visibile solo via Ingress. Storico persistente 10080 campioni circa 7 giorni. Write: read-back abilitato di default con write_readback, confronto REAL float32, messaggi più specifici; nessun retry. Un read-back fallito non prova che la scrittura non sia avvenuta. Write resta disabilitato di default. Multi Read conserva results negli errori quando presenti. La palette mantiene i tipi dei nodi precedenti. Backup ripristina automaticamente le sottoscrizioni, non le opzioni Supervisor. Collaudo reale obbligatorio; non usare su funzioni di sicurezza. 


## 0.8.0 combined milestones
Palette Read, Multi Read, Subscribe, Status, Write. Write disabled by default; exact allowlist, scalar type precheck, explicit confirmation, five-second queue expiry, two-second rate limit, in-memory duplicate detection, no application retry. Broker ACL and trusted publishers required; never use for safety-critical or actuator tags during testing. A failed or timed-out write may have executed; independently verify. Diagnostic history: 1440 minute samples persisted, counters reset on restart. Backup exports subscriptions and non-secret settings; restore replaces subscriptions only, settings manually restored via HA configuration. Credentials and write permissions excluded. Discovery cleanup best effort. Node-RED Subscribe creates persistent gateway subscriptions on inject, unsubscribe explicitly; output includes acknowledgment and subsequent states. Multi Read accepts array in msg.payload or fixed comma-separated tags; partial failures go to error output. Status emits diagnostics and supports inject. Palette update manual, same broker config and Read node type. Hardware tests pending.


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
