# SyncLogix 0.9.3 — Manuale operativo

Gateway MQTT per PLC Rockwell EtherNet/IP, con interfaccia Home Assistant e palette nativa Node-RED. Versione sperimentale: utilizzare inizialmente su variabili di prova, non per funzioni di sicurezza.

## 1. Configurazione dell'applicazione

Impostazioni → Applicazioni → SyncLogix → Configurazione. Salvare e riavviare dopo ogni modifica. Il driver usa Standard Forward Open (500 byte), per compatibilità con controller legacy. Il primo accesso al PLC carica il catalogo e può richiedere più tempo. Compatibilità di lettura verificata su CompactLogix 1769-L35E/B firmware 17.12; altre combinazioni richiedono collaudo.

| Opzione | Default | Significato |
|---|---|---|
| plc_path | vuoto | IP PLC o percorso CIP, es. 192.0.2.10/0 (indirizzo di esempio) |
| mqtt_host | core-mosquitto | Broker MQTT |
| mqtt_port | 1883 | Porta broker |
| mqtt_username / mqtt_password | vuoti | Credenziali MQTT dedicate, obbligatorie |
| base_topic | synclogix | Prefisso dei topic |
| client_id | synclogix | Identificativo MQTT univoco |
| socket_timeout | 5 | Timeout socket in secondi (2–15) |
| min_request_interval_ms | 1000 | Pausa minima fra operazioni (1000–60000 ms) |
| reconnect_delay_seconds | 10 | Attesa riconnessione (5–300 s) |
| refresh_cooldown_seconds | 60 | Attesa fra refresh catalogo (30–3600 s) |
| init_program_tags | true | Include Program Tags nel catalogo |
| log_level | info | info, debug, warning, error |
| polling_enabled | false | Abilita sottoscrizioni periodiche |
| discovery_prefix | homeassistant | Prefisso MQTT Discovery |
| write_enabled | false | Abilita scrittura controllata |
| write_allowlist | [] | Elenco esatto TAG autorizzati |

Usare credenziali MQTT con ACL limitate ai topic necessari. Non esporre MQTT a Internet. Non cambiare base_topic, client_id o discovery_prefix senza pianificare la rimozione delle precedenti configurazioni Discovery retained.

## 2. Interfaccia web

Aprire SyncLogix dalla barra laterale di Home Assistant (Ingress amministratore). La dashboard mostra MQTT, ultimo stato PLC, latenza, catalogo, contatori letture/scritture, coda, sottoscrizioni, Discovery e polling. Non è un heartbeat continuo del PLC.

- **Lettura manuale:** un TAG per riga, fino a 20. Il nome è case-sensitive.
- **Catalogo:** Carica catalogo, ricerca nome/tipo, Espandi per membri UDT scalari, Seleziona per lettura, Monitora per sottoscrizione. Array: indice manuale. Ricerca nel livello corrente. STRUCT include UDT e strutture predefinite.
- **Sottoscrizioni:** creazione, modifica con stesso ID, eliminazione, ultimo valore osservato e timestamp.
- **Palette Node-RED:** download del pacchetto nativo; guida MQTT e istruzioni di installazione nella presente documentazione.
- **Diagnostica:** JSON corrente, storico e backup/ripristino.

## 3. Protocollo MQTT

Sostituire il prefisso synclogix se personalizzato. Iscriversi a synclogix/response/# prima della richiesta. Richieste non retained; ID univoci (1–64 caratteri ASCII alfanumerici, underscore e trattino). QoS 1 per letture e sottoscrizioni; il nodo Write usa QoS 0 per evitare ritrasmissione QoS 1. Le risposte sono correlate tramite ID, non tramite ordine.

| Topic (dopo il prefisso) | Payload JSON di esempio |
|---|---|
| request/read | {"id":"r1","tag":"ExampleTag"} |
| request/read | {"id":"r2","tags":["ExampleTag","ExampleArray[0]"]} |
| request/tags | {"id":"r3","offset":0,"limit":100} |
| request/refresh | {"id":"r4"} |
| request/subscribe | {"id":"r5","subscription_id":"temperature","tag":"Example.Value","interval_ms":5000,"persist":true} |
| request/list | {"id":"r6"} |
| request/unsubscribe | {"id":"r7","subscription_id":"temperature"} |

Risposta su synclogix/response/ID: id, operation, timestamp UTC, success, quality, tag, value, type, duration_ms se disponibile, error in caso di fallimento. Lettura multipla: results per TAG; success è true solo se tutte le letture riescono. Il catalogo MQTT è paginato.

Limiti: 20 TAG per richiesta, conteggio array {N} fino a 100, richieste MQTT fino a 8 KiB, risposte fino a 256 KiB, coda 32. Scadenza richieste in coda 120 secondi (write 5 secondi). Il refresh automatico/manuale del catalogo è limitato dal cooldown.

Topic spontanei:

- synclogix/status: online/offline retained, con last will.
- synclogix/diagnostics: JSON ogni 10 secondi, non retained.
- synclogix/state/ID: valore sottoscrizione, QoS 1, non retained.

## 4. Sottoscrizioni persistenti

Abilitare polling_enabled e riavviare. Dalla pagina web scegliere ID univoco (es. temperatura_19), TAG esatto, intervallo minimo 5000 ms, heartbeat (default 30 s) e pubblicazione su variazione. I dati sono pubblicati al primo campione, alle variazioni e al successivo ciclo utile dopo l'heartbeat. Se la pubblicazione su variazione è disattivata, pubblica a ogni lettura utile.

Massimo 32 sottoscrizioni, 20 per gruppo. Le richieste manuali hanno priorità; gli intervalli sono best effort e non garantiti. Senza polling abilitato non ci sono letture cicliche. Le sottoscrizioni persistenti sono salvate in /data/subscriptions.json. Un ID riutilizzato modifica la configurazione precedente.

## 5. MQTT Discovery in Home Assistant

Nella sottoscrizione attivare Crea entità automaticamente. Selezionare sensor oppure binary_sensor. Impostare nome, device class, unità e state class compatibili con il dato reale. Per un BOOL scegliere binary_sensor senza unità o state class. Valori ammessi: booleani oppure numeri 0/1.

Esempio sensore di temperatura (solo se il TAG misura effettivamente gradi Celsius): sensor, temperature, °C, measurement. Il dispositivo SyncLogix appare in Impostazioni → Dispositivi e servizi → MQTT.

La disponibilità dipende da stato gateway, qualità del dato e scadenza. expire_after = 3 × max(intervallo in secondi, heartbeat) + 10 secondi. Discovery è retained, i valori no. Rimozione e aggiornamento richiedono broker connesso; in caso di interruzione possono rimanere configurazioni retained da eliminare manualmente. Le automazioni devono gestire indisponibilità e dati obsoleti.

## 6. Palette nativa Node-RED 0.9.3

Dalla pagina web SyncLogix → Palette Node-RED scaricare node-red-contrib-synclogix-0.9.3.tgz. Nel gestore palette di Node-RED selezionare Installa → Upload module tgz file → scegliere il file → Upload. Riavviare Node-RED se richiesto. Per aggiornare, installare il nuovo pacchetto con lo stesso nome; conservare i flow e le credenziali. Il pacchetto non è pubblicato sul registry npm e richiede la dipendenza mqtt installabile nell'ambiente Node-RED.

Configurare un broker SyncLogix condiviso: URL mqtt://core-mosquitto:1883 (o proprio broker), credenziali, base topic uguale all'add-on. Attendere la diagnostica prima di inviare richieste.

| Nodo | Ingresso | Prima uscita |
|---|---|---|
| Read | TAG fisso o msg.topic | Valore PLC in msg.payload |
| Multi Read | TAG separati da virgola/riga o array di TAG in msg.payload | Array results |
| Subscribe | ID, TAG fisso o msg.topic, intervallo; Inject per attivare | Conferma sottoscrizione e poi valori |
| Status | Automatico ogni 10 s o Inject per ultimo dato disponibile | JSON diagnostico |
| Write | TAG fisso o msg.topic, valore scalare in msg.payload, msg.confirm boolean true | Valore richiesto, se confermato dal driver |

Per Multi Read con indici multidimensionali usare array di stringhe in msg.payload, non il separatore virgola. I fallimenti parziali passano alla seconda uscita; i risultati parziali sono disponibili in msg.synclogix.error.results. Per Subscribe impostare msg.action = "unsubscribe" per rimuovere la sottoscrizione; il semplice redeploy non la elimina. Il nodo Subscribe non crea Discovery automaticamente; configurarlo dalla web UI se necessario.

Seconda uscita: errore, payload null e msg.synclogix.error (anche per errori di comunicazione). Read aggiunge metadati in msg.synclogix. Il colore dinamico è quello dell'indicatore sotto il nodo: verde ultima operazione riuscita, giallo attesa, rosso errore/offline. Timeout predefinito 15000 ms, massimo 16 richieste pendenti per nodo e 32 per broker. La diagnostica assente per 35 s dopo connessione valida indica gateway non aggiornato. Un nodo inattivo non verifica continuamente il PLC.

## 7. Write: protezioni e collaudo

Write è disabilitato di default. La lista write_allowlist autorizza soltanto i nomi esatti, rispettando le maiuscole; nessuna wildcard o autorizzazione automatica dei membri UDT. Le scritture con indici array, conteggi array o scope Program: sono escluse dalla versione corrente. La scrittura di bit numerici deve ancora essere collaudata.

Prima di qualsiasi prova verificare che la variabile sia interna, dedicata ai test e non collegata ad attuatori, uscite fisiche, interblocchi o protezioni. Solo allora configurare write_enabled e write_allowlist per quella variabile di prova. Richiesta esplicita msg.confirm = true (booleano, non stringa). Il driver legge il TAG prima di scrivere e verifica tipo e intervallo. Nessun arrotondamento automatico, nessun retry applicativo. Frequenza massima teorica una scrittura ogni 2 s; controllo ID duplicati in memoria (ultimi 4096 ID registrati, non persistente).

| Tipo PLC | Valori ammessi |
|---|---|
| BOOL | true / false, non 0 / 1 |
| SINT | intero -128…127 |
| INT | intero -32768…32767 |
| DINT | intero -2147483648…2147483647 |
| LINT | intero signed 64 bit; attenzione alla precisione JavaScript (2^53-1) |
| REAL | numero finito entro circa ±3,402823466e38 |

STRING, strutture intere e altri tipi non supportati in scrittura. JavaScript serializza 12.0 come 12; 12.75 non è ammesso per INT/DINT. Il successo include verified=true quando il read-back è abilitato e riuscito. Timeout o mancata conferma non dimostrano che il comando non sia stato eseguito: verificare separatamente e non ripetere automaticamente.

### Errori Write e diagnosi

Configurare Debug sulla seconda uscita come complete msg object. Espandere msg.synclogix.error.code; il nodo mostra codice e messaggio.

| Codice/messaggio | Causa |
|---|---|
| msg.confirm must be true | Conferma booleana assente |
| WRITE_DISABLED | Write disattivato |
| TAG_NOT_ALLOWED | Nome non autorizzato o sintassi esclusa |
| CONFIRM_REQUIRED | Conferma mancante lato gateway |
| INVALID_SCALAR | Valore non booleano/numerico finito |
| TYPE_CHECK_FAILED | Lettura preliminare fallita, tipo non supportato, incompatibilità o fuori range |
| WRITE_RATE_LIMIT | Scritture troppo vicine |
| DUPLICATE_WRITE | ID già registrato |
| REQUEST_EXPIRED | Richiesta scaduta in coda |
| WRITE_UNCONFIRMED | Esito non confermato |
| TIMEOUT / PLC_ERROR / OFFLINE | Verificare gateway, broker e collegamento PLC |

Il controllo del tipo restituisce il tipo atteso e il tipo ricevuto; read-back abilitato di default.

## 8. Advanced Diagnostics
Aprire Advanced Diagnostics nella pagina web, scegliere il periodo e aggiornare i grafici.

La diagnostica è pensata per i test prolungati. I contatori sono per sessione; la latenza è l'ultima lettura misurata, non la media né il massimo. Lo stato PLC descrive l'ultima operazione osservata e può essere vecchio.

| Campo | Significato |
|---|---|
| plc_state | not_tested, connecting, session_open, read_ok, partial_read, read_failed, error |
| mqtt_connected | Stato connessione broker |
| reads_ok / reads_failed | Letture riuscite/fallite |
| writes_ok / writes_failed | Scritture riuscite/fallite; non tutte le richieste rifiutate prima dell'esecuzione sono incluse |
| rejected | Richieste rifiutate |
| reconnects | Aperture sessione PLC, inclusa la prima |
| mqtt_disconnects | Disconnessioni MQTT osservate |
| last_success | Ultima lettura riuscita |
| last_latency_ms | Ultima latenza lettura CIP |
| queue_depth | Richieste in coda |
| tag_count | TAG principali nel catalogo |
| worker_age_seconds | Età ultimo aggiornamento worker |
| active_subscriptions / discovery_entities | Configurazioni presenti, non prova di attività effettiva |
| polling_enabled / write_enabled | Funzioni abilitate |
| uptime_seconds | Durata sessione applicazione |

Storico: campione circa ogni minuto, fino a 10080 campioni, salvati in /data/diagnostics-history.json e conservati dopo riavvio. Esportazione JSON dalla web UI. Non contiene tutte le singole transazioni, ; i grafici visualizzano campioni e delta. Per confrontare contatori dopo riavvio usare uptime e timestamp. Il report corrente esportato omette ultimo errore dettagliato e nomi ultimi TAG; controllare comunque prima di condividerlo.

## 9. Backup e ripristino

Dalla sezione Storico e backup scaricare il file JSON. Include sottoscrizioni, Discovery e impostazioni non segrete come riferimento. Il ripristino richiede conferma e broker connesso, sostituisce tutte le sottoscrizioni, le rende persistenti e ripubblica Discovery. Non modifica automaticamente le opzioni del Supervisor. Credenziali MQTT e autorizzazioni Write sono escluse: reinserire manualmente le impostazioni necessarie. Non contiene flow Node-RED, dati PLC o storico diagnostico (esportabile separatamente). Conservare il file localmente: contiene nomi TAG e informazioni di rete. Per un backup completo usare anche il backup nativo Home Assistant e quello di Node-RED.

## 10. Checklist collaudo

- Verificare versione applicazione/palette, icona e accesso Ingress.
- Caricare catalogo, espandere UDT, leggere uno e più TAG noti.
- Verificare Read fisso e dinamico, Multi Read e seconda uscita con TAG inesistente.
- Creare sottoscrizione, controllare aggiornamenti, modificare intervallo e verificare persistenza dopo riavvio.
- Creare sensor e binary_sensor Discovery; verificare disponibilità dopo arresto/ripartenza del solo SyncLogix.
- Verificare Status, rosso offline e recupero alla successiva lettura.
- Esportare backup, ripristinare in ambiente di prova, verificare elenco e Discovery.
- Esportare diagnostica e storico, controllare errori e latenza per più giorni.
- Write: solo variabili interne dedicate, verificare rifiuto con Write disattivato, mancata autorizzazione e tipi incompatibili prima di qualsiasi test positivo. Dopo il test disabilitare Write.

Non interrompere PLC, broker o automazioni di produzione per effettuare prove di guasto. Non usare SyncLogix per funzioni di sicurezza.

## Supporto

Repository: https://github.com/djlover/SyncLogix
In caso di errore raccogliere versione, registro add-on, JSON diagnostico, messaggio completo della seconda uscita Node-RED e orario del test. Non condividere credenziali.

## 0.9.3 — candidata al collaudo
Advanced Diagnostics: selezione 1/6/12/24/168 ore, grafici locali canvas, min/media/max delle latenze campionate (non di tutte le operazioni), delta dei contatori con esclusione dei reset rilevati, CSV e JSON, ultimi errori della sessione (max 200, mostrati 30), whitelist visibile solo via Ingress. Storico persistente 10080 campioni circa 7 giorni. Write: read-back abilitato di default con write_readback, confronto REAL float32, messaggi più specifici; nessun retry. Un read-back fallito non prova che la scrittura non sia avvenuta. Write resta disabilitato di default. Multi Read conserva results negli errori quando presenti. La palette mantiene i tipi dei nodi precedenti. Backup ripristina automaticamente le sottoscrizioni, non le opzioni Supervisor. Collaudo reale obbligatorio; non usare su funzioni di sicurezza. 

## 0.9.3 — interfaccia compatta
Sottoscrizioni in tabella ordinata per ID con filtro, una riga per elemento, orario locale HH:mm:ss e timestamp completo al passaggio del mouse, qualità dell'ultima lettura, pulsanti Modifica/Elimina affiancati. Su schermi stretti scorrimento orizzontale. Editor, helper MQTT, risposta JSON, guida dettagliata, registro errori e whitelist espandibili. Grafici affiancati quando lo spazio lo consente. Messaggi operativi vicino alle azioni. Nessuna modifica al motore CIP, polling, protezioni Write o runtime palette.

## 0.9.3 — dashboard e guida
Dashboard raggruppata in Server/MQTT, PLC/EtherNet/IP, Home Assistant e Scrittura controllata, con colori e icone SVG locali. Stato PLC riferito all'ultima operazione; numero entità Discovery indica configurazioni, non disponibilità reale HA. La guida MQTT e le istruzioni Node-RED sono nella scheda Documentazione dell'add-on; nella web UI rimane il download della palette e gli helper operativi espandibili. Nessuna modifica al motore CIP, polling o runtime palette.

## 0.9.3 — Catalogo TAG
Solo rifinitura del catalogo dalla base 0.9.2: tabella compatta con intestazioni fisse, righe alternate, colonne Nome TAG, Tipo/struttura, Dimensioni e Azioni. Filtri indipendenti nelle intestazioni Nome e Tipo, attivabili con icona imbuto; ricerca combinata su tutta la cache del livello corrente prima della paginazione. Espansione UDT e pulsanti Seleziona/Monitora invariati. Nessuna modifica alle sottoscrizioni, dashboard, guida, driver o runtime palette.
