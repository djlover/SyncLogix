import json
import logging
import queue
import re
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from importlib.metadata import version

import paho.mqtt.client as mqtt
from pycomm3 import LogixDriver
from protocol import decode, read_tags, page, stamp, valid_id

VERSION = "0.1.0"
cfg = json.loads(Path("/data/options.json").read_text())
logging.basicConfig(level=getattr(logging, cfg["log_level"].upper()), format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("synclogix")
# Driver debug may expose tag values and raw packets; keep library logging at WARNING.
logging.getLogger("pycomm3").setLevel(logging.WARNING)
base = cfg["base_topic"].strip("/")
if not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", base):
    raise SystemExit("Invalid MQTT base topic")
if not cfg["plc_path"].strip() or not cfg["mqtt_username"] or not cfg["mqtt_password"]:
    raise SystemExit("Set PLC path and dedicated MQTT credentials in Configuration")
jobs = queue.Queue(maxsize=32)
stop = threading.Event()
connected = threading.Event()
stats_lock = threading.Lock()
started = time.monotonic()
stats = dict(plc_state="not_tested", mqtt_connected=False, reads_ok=0, reads_failed=0,
             rejected=0, reconnects=0, tag_count=0, last_success=None, last_error=None,
             last_latency_ms=None, model=None, firmware=None, worker_tick=started)
plc = None
last_refresh = -1e9
next_connect = 0.0

def update(**kw):
    with stats_lock:
        stats.update(kw)

def count(key, n=1):
    with stats_lock:
        stats[key] += n

def snapshot():
    with stats_lock:
        result = stats.copy()
    result["worker_age_seconds"] = round(time.monotonic() - result.pop("worker_tick"), 1)
    result.update(version=VERSION, pycomm3=version("pycomm3"), paho_mqtt=version("paho-mqtt"),
                  uptime_seconds=int(time.monotonic()-started), queue_depth=jobs.qsize(),
                  write_enabled=False, timestamp=stamp())
    return result

def publish(topic, data, retain=False):
    if not connected.is_set():
        return
    try:
        payload = json.dumps(data, ensure_ascii=False, allow_nan=False)
        if len(payload.encode()) > 262144:
            raise ValueError("response too large")
        client.publish(topic, payload, qos=1, retain=retain)
    except (TypeError, ValueError):
        if isinstance(data, dict) and valid_id(data.get("id")):
            client.publish(topic, json.dumps(dict(id=data["id"], success=False,
                error={"code":"RESPONSE_ENCODING", "message":"Value cannot be represented or exceeds response limit"},
                timestamp=stamp())), qos=1)

def reply(req, op, **fields):
    publish(base + "/response/" + req["id"], dict(id=req["id"], operation=op, timestamp=stamp(), **fields))

def reject(req, op, code, message):
    count("rejected")
    reply(req, op, success=False, quality="bad", error=dict(code=code, message=message))

def on_connect(c, userdata, flags, reason, properties):
    if reason.is_failure:
        log.warning("MQTT connection refused: %s", reason)
        return
    connected.set()
    update(mqtt_connected=True)
    c.subscribe(base + "/request/+", qos=1)
    c.publish(base + "/status", "online", qos=1, retain=True)
    log.info("MQTT connected")

def on_disconnect(c, userdata, flags, reason, properties):
    connected.clear()
    update(mqtt_connected=False)
    log.warning("MQTT disconnected: %s", reason)

def on_message(c, userdata, message):
    op = message.topic.rsplit("/", 1)[-1]
    try:
        req = decode(message.payload)
    except (ValueError, UnicodeError):
        count("rejected")
        return
    if message.retain:
        reject(req, op, "RETAINED_REQUEST", "Retained requests are not accepted")
    elif op == "write":
        reject(req, op, "WRITE_DISABLED", "PLC writes are not implemented")
    elif op not in ("read", "tags", "refresh"):
        reject(req, op, "UNKNOWN_OPERATION", "Unsupported operation")
    else:
        try:
            if op == "read":
                read_tags(req)
            elif op == "tags":
                page(req)
            jobs.put_nowait((time.monotonic(), op, req))
        except ValueError as exc:
            reject(req, op, "BAD_REQUEST", str(exc))
        except queue.Full:
            reject(req, op, "QUEUE_FULL", "Try later")

def close_plc():
    global plc
    old, plc = plc, None
    if old is not None:
        try:
            old.close()
        except Exception:
            log.warning("PLC session close failed")

def ensure_plc():
    global plc, next_connect, last_refresh
    if plc is not None and plc.connected:
        return plc
    if time.monotonic() < next_connect:
        raise RuntimeError("PLC reconnect cooldown")
    close_plc()
    next_connect = time.monotonic() + cfg["reconnect_delay_seconds"]
    update(plc_state="connecting")
    driver = LogixDriver(cfg["plc_path"], init_program_tags=cfg["init_program_tags"])
    # pycomm3 1.2.14 uses these internal keys; pin dependency.
    driver._cfg["extended forward open"] = False
    driver._cfg["connection_size"] = 500
    driver._cfg["socket_timeout"] = cfg["socket_timeout"]
    plc = driver
    if not driver.open():
        raise RuntimeError("PLC open failed")
    last_refresh = time.monotonic()
    info = driver.info
    update(plc_state="session_open", tag_count=len(driver.tags),
           model=str(info.get("product_name", info.get("product_type", ""))),
           firmware=info.get("revision"))
    count("reconnects")
    log.info("PLC session open; catalog entries=%d", len(driver.tags))
    return driver

def refresh(driver):
    global last_refresh
    if time.monotonic()-last_refresh < cfg["refresh_cooldown_seconds"]:
        return False
    last_refresh = time.monotonic()
    driver.get_tag_list(program="*" if cfg["init_program_tags"] else None)
    update(tag_count=len(driver.tags))
    return True

def root_tag(tag):
    if tag.startswith("Program:") and "." in tag:
        scope, remainder = tag.split(".", 1)
        return scope + "." + re.split(r"[\[.{]", remainder, maxsplit=1)[0]
    return re.split(r"[\[.{]", tag, maxsplit=1)[0]

def process(op, req):
    driver = ensure_plc()
    if op == "tags":
        offset, limit = page(req)
        names = sorted(driver.tags)
        reply(req, op, success=True, total=len(names), offset=offset,
              tags=names[offset:offset+limit])
        return
    if op == "refresh":
        refreshed = refresh(driver)
        reply(req, op, success=refreshed, tag_count=len(driver.tags),
              **({} if refreshed else {"error":{"code":"REFRESH_COOLDOWN","message":"Catalog recently loaded"}}))
        return
    tags = read_tags(req)
    if any(root_tag(tag) not in driver.tags for tag in tags):
        refresh(driver)
    begin = time.monotonic()
    result = driver.read(*tags)
    results = result if isinstance(result, list) else [result]
    elapsed = round((time.monotonic()-begin)*1000, 1)
    output = []
    for requested, item in zip(tags, results):
        ok = bool(item)
        row = dict(tag=requested, value=item.value if ok else None,
                   type=item.type if ok else None, quality="good" if ok else "bad", success=ok)
        if not ok:
            row["error"] = {"code":"PLC_READ_FAILED","message":str(item.error)[:300]}
            count("reads_failed")
        else:
            count("reads_ok")
        output.append(row)
    if len(output) != len(tags):
        raise RuntimeError("Unexpected PLC response count")
    if any(x["success"] for x in output):
        update(plc_state="read_ok", last_success=stamp(), last_latency_ms=elapsed, last_error=None)
    else:
        update(plc_state="read_failed", last_latency_ms=elapsed, last_error="PLC_READ_FAILED")
    if "tag" in req:
        reply(req, op, duration_ms=elapsed, **output[0])
    else:
        reply(req, op, success=all(x["success"] for x in output), results=output, duration_ms=elapsed)

def worker():
    global next_connect
    while not stop.is_set():
        update(worker_tick=time.monotonic())
        try:
            queued, op, req = jobs.get(timeout=0.5)
        except queue.Empty:
            continue
        try:
            if time.monotonic()-queued > 120 or not connected.is_set():
                reject(req, op, "REQUEST_EXPIRED", "Request expired or MQTT disconnected")
            else:
                process(op, req)
        except Exception as exc:
            # Do not log addresses, credentials or full packet contents.
            log.warning("PLC operation failed: %s", type(exc).__name__)
            if op == "read":
                count("reads_failed")
            update(plc_state="error", last_error=type(exc).__name__)
            close_plc()
            next_connect = time.monotonic()+cfg["reconnect_delay_seconds"]
            reply(req, op, success=False, quality="bad",
                  error=dict(code="PLC_ERROR", message=type(exc).__name__))
        finally:
            jobs.task_done()
        stop.wait(cfg["min_request_interval_ms"]/1000)
    close_plc()

HTML = """<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SyncLogix</title><style>body{font:16px system-ui;background:#101923;color:#e3edf5;max-width:900px;margin:2rem auto;padding:1rem}a{color:#5bd2f1}pre,section{background:#1b2b39;padding:1rem;border-radius:10px;overflow:auto}h1{color:#5bd2f1}</style><h1>SyncLogix 0.1.0</h1><p>Gateway CIP / MQTT — sola lettura</p><section><h2>Diagnostica</h2><pre id="status">Loading...</pre><a href="diagnostics">Apri JSON diagnostica</a></section><section><h2>Guida MQTT Read</h2><p>Ascolta il topic di risposta prima di inviare una richiesta non retained.</p><pre>synclogix/request/read
{"id":"test_001","tag":"ExampleTag"}

synclogix/response/test_001</pre><p>Lettura multipla: usa tags invece di tag. Usa il prefisso configurato. La prima lettura carica il catalogo. I dati non sono un heartbeat del PLC.</p><h2>Write API</h2><p>Non implementata in questa versione.</p></section><script>async function refresh(){try{const r=await fetch('diagnostics',{cache:'no-store'});document.getElementById('status').textContent=JSON.stringify(await r.json(),null,2)}catch(e){document.getElementById('status').textContent='Diagnostica non disponibile'}}refresh();setInterval(refresh,5000)</script></html>"""

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?", 1)[0].rstrip("/")
        if path.endswith("/health"):
            data = snapshot()
            healthy = data["worker_age_seconds"] < 180
            body = json.dumps({"healthy":healthy}).encode()
            self.send_response(200 if healthy else 503)
            content_type = "application/json"
        elif path.endswith("/diagnostics"):
            body = json.dumps(snapshot()).encode()
            self.send_response(200)
            content_type = "application/json"
        else:
            body = HTML.encode()
            self.send_response(200)
            content_type = "text/html; charset=utf-8"
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, fmt, *args):
        pass

def shutdown(signum, frame):
    stop.set()

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cfg["client_id"], clean_session=True)
client.username_pw_set(cfg["mqtt_username"], cfg["mqtt_password"])
client.will_set(base + "/status", "offline", qos=1, retain=True)
client.max_queued_messages_set(64)
client.max_inflight_messages_set(10)
client.reconnect_delay_set(min_delay=5, max_delay=60)
client.on_connect = on_connect
client.on_disconnect = on_disconnect
client.on_message = on_message
signal.signal(signal.SIGTERM, shutdown)
signal.signal(signal.SIGINT, shutdown)
server = HTTPServer(("0.0.0.0", 8099), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
t = threading.Thread(target=worker, daemon=True)
t.start()
client.connect_async(cfg["mqtt_host"], cfg["mqtt_port"], keepalive=30)
client.loop_start()
log.info("SyncLogix %s started in read-only mode", VERSION)
try:
    while not stop.wait(10):
        publish(base + "/diagnostics", snapshot())
finally:
    if connected.is_set():
        try:
            client.publish(base + "/status", "offline", qos=1, retain=True).wait_for_publish(timeout=2)
        except Exception:
            pass
    client.disconnect()
    client.loop_stop()
    server.shutdown()
    t.join(timeout=10)
