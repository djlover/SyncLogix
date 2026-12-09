import json
import logging
import queue
import re
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from uuid import uuid4
from collections import OrderedDict
from urllib.parse import urlsplit, parse_qs
from webui import HTML
from catalog import build_catalog
from subscriptions import Subscriptions
from advanced import validate_write, check_type, restore_items, History, write_matches, WRITE_ERRORS
import csv
import io
from collections import deque
from discovery import config_topic, config_payload
from pathlib import Path
from importlib.metadata import version

import paho.mqtt.client as mqtt
from pycomm3 import LogixDriver
from protocol import decode, read_tags, page, stamp, valid_id

VERSION = "0.9.3"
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
stats = dict(writes_ok=0,writes_failed=0,mqtt_disconnects=0,plc_state="not_tested", mqtt_connected=False, reads_ok=0, reads_failed=0,
             rejected=0, reconnects=0, tag_count=0, last_success=None, last_error=None,
             last_latency_ms=None, model=None, firmware=None, worker_tick=started)
web_results = OrderedDict()
web_lock = threading.Lock()
catalog = ((), {})
subscriptions = Subscriptions('/data/subscriptions.json')
subscription_view = tuple(subscriptions.items.values())
poll_enabled = cfg.get('polling_enabled', False)
discovery_prefix = cfg.get('discovery_prefix','homeassistant').strip('/')
if not re.fullmatch(r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*', discovery_prefix):
    raise SystemExit('Invalid discovery prefix')
rediscover = threading.Event()
state_cache = {}
state_lock = threading.Lock()
plc = None
last_refresh = -1e9
next_connect = 0.0
history = History('/data/diagnostics-history.json')
history_lock = threading.Lock()
write_seen = OrderedDict()
write_last = 0.0
error_events = deque(maxlen=200)
event_lock = threading.Lock()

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
    result.update(discovery_entities=sum(bool(x.get("discovery")) for x in subscription_view), version=VERSION, pycomm3=version("pycomm3"), paho_mqtt=version("paho-mqtt"),
                  uptime_seconds=int(time.monotonic()-started), queue_depth=jobs.qsize(),
                  write_enabled=cfg.get('write_enabled',False), polling_enabled=poll_enabled, active_subscriptions=len(subscription_view), timestamp=stamp())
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
    result = dict(id=req["id"], operation=op, timestamp=stamp(), **fields)
    if result.get("success") is False:
        err = result.get("error", {})
        with event_lock:
            error_events.append(dict(timestamp=result["timestamp"],operation=op,code=err.get("code","PARTIAL_OR_FAILED")))
    if req.get("_web") is True:
        try:
            encoded = json.dumps(result, allow_nan=False)
            if len(encoded.encode()) > 262144:
                raise ValueError("Response too large")
        except (TypeError, ValueError):
            result = dict(id=req["id"], success=False, error={"code":"RESPONSE_ENCODING","message":"Unsupported or oversized value"})
        with web_lock:
            if req["id"] in web_results:
                web_results[req["id"]] = result
        return
    publish(base + "/response/" + req["id"], result)

def reject(req, op, code, message):
    count("rejected")
    reply(req, op, success=False, quality="bad", error=dict(code=code, message=message))

def announce(item):
    d = item.get("discovery")
    if not d or not connected.is_set():
        return
    topic = config_topic(discovery_prefix,base,cfg["client_id"],item["id"],d["component"])
    client.publish(topic,json.dumps(config_payload(base,cfg["client_id"],item)),qos=1,retain=True)

def clear_discovery(item):
    if item and item.get("discovery"):
        d = item["discovery"]
        topic = config_topic(discovery_prefix,base,cfg["client_id"],item["id"],d["component"])
        client.publish(topic,b"",qos=1,retain=True)

def on_connect(c, userdata, flags, reason, properties):
    if reason.is_failure:
        log.warning("MQTT connection refused: %s", reason)
        return
    connected.set()
    update(mqtt_connected=True)
    c.subscribe(base + "/request/+", qos=1)
    c.subscribe(discovery_prefix + "/status", qos=1)
    rediscover.set()
    c.publish(base + "/status", "online", qos=1, retain=True)
    log.info("MQTT connected")

def on_disconnect(c, userdata, flags, reason, properties):
    connected.clear()
    update(mqtt_connected=False)
    count("mqtt_disconnects")
    log.warning("MQTT disconnected: %s", reason)

def on_message(c, userdata, message):
    if message.topic == discovery_prefix + "/status":
        if message.payload == b"online":
            rediscover.set()
        return
    op = message.topic.rsplit("/", 1)[-1]
    try:
        req = decode(message.payload)
        req.pop("_web", None)
    except (ValueError, UnicodeError):
        count("rejected")
        return
    if message.retain:
        reject(req, op, "RETAINED_REQUEST", "Retained requests are not accepted")
    elif op == "write" and not cfg.get("write_enabled",False):
        reject(req, op, "WRITE_DISABLED", "PLC writes disabled")
    elif op not in ("read", "tags", "refresh", "subscribe", "unsubscribe", "list", "write"):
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
    global plc, next_connect, last_refresh, catalog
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
    catalog = build_catalog(driver.tags)
    info = driver.info
    update(plc_state="session_open", tag_count=len(driver.tags),
           model=str(info.get("product_name", info.get("product_type", ""))),
           firmware=info.get("revision"))
    count("reconnects")
    log.info("PLC session open; catalog entries=%d", len(driver.tags))
    return driver

def refresh(driver):
    global last_refresh, catalog
    if time.monotonic()-last_refresh < cfg["refresh_cooldown_seconds"]:
        return False
    last_refresh = time.monotonic()
    driver.get_tag_list(program="*" if cfg["init_program_tags"] else None)
    catalog = build_catalog(driver.tags)
    update(tag_count=len(driver.tags))
    return True

def root_tag(tag):
    if tag.startswith("Program:") and "." in tag:
        scope, remainder = tag.split(".", 1)
        return scope + "." + re.split(r"[\[.{]", remainder, maxsplit=1)[0]
    return re.split(r"[\[.{]", tag, maxsplit=1)[0]

def process(op, req):
    global subscription_view, write_last
    if op == "restore":
        try:
            if req.get("_web") is not True or req.get("confirm") is not True:
                raise ValueError("Confirmation required")
            new = restore_items(req.get("backup"))
            if not connected.is_set():
                raise ValueError("MQTT must be connected")
            old = dict(subscriptions.items)
            subscriptions.save(new)
            subscriptions.items = new
            subscriptions.runtime = {sid:dict(due=0,last=None,sent=0) for sid in new}
            subscription_view = tuple(new.values())
            with state_lock:
                state_cache.clear()
            for item in old.values():
                clear_discovery(item)
            for item in new.values():
                announce(item)
            reply(req,op,success=True,count=len(new))
        except (ValueError,OSError) as exc:
            reject(req,op,"RESTORE_FAILED",str(exc) if isinstance(exc,ValueError) else "Persistence failed")
        return
    if op == "write":
        try:
            tag,value = validate_write(req,cfg)
            if time.monotonic()-write_last < 2:
                raise ValueError("WRITE_RATE_LIMIT")
            if req["id"] in write_seen:
                raise ValueError("DUPLICATE_WRITE")
            # Only exact configured scalar tags; no retries or arbitrary paths.
            driver = ensure_plc()
            before = driver.read(tag)
            if not before:
                count("writes_failed")
                reject(req,op,"TYPE_CHECK_FAILED","Lettura preliminare del TAG fallita")
                return
            if not check_type(before.type,value):
                count("writes_failed")
                reject(req,op,"TYPE_CHECK_FAILED",f"Atteso {before.type}; ricevuto {type(value).__name__} incompatibile o fuori range")
                return
            if not connected.is_set():
                raise ValueError("MQTT_OFFLINE")
            write_seen[req["id"]] = True
            if len(write_seen)>4096:
                write_seen.popitem(last=False)
            write_last = time.monotonic()
            result = driver.write((tag,value))
            if not result:
                count("writes_failed")
                reply(req,op,success=False,quality="bad",tag=tag,error={"code":"WRITE_UNCONFIRMED","message":"Write not confirmed; verify PLC independently"})
                return
            if cfg.get("write_readback",True):
                try:
                    after = driver.read(tag)
                    verified = bool(after) and write_matches(before.type,value,after.value)
                except Exception:
                    verified = False
                if not verified:
                    count("writes_failed")
                    reply(req,op,success=False,quality="bad",tag=tag,error={"code":"READBACK_FAILED","message":"Scrittura inviata; verifica non riuscita. Non ripetere automaticamente."})
                    return
            count("writes_ok")
            reply(req,op,success=True,quality="good",tag=tag,value=value,type=before.type,verified=cfg.get("write_readback",True))
        except ValueError as exc:
            count("writes_failed")
            reject(req,op,str(exc),WRITE_ERRORS.get(str(exc),"Richiesta di scrittura non valida"))
        return
    if op in ("subscribe", "unsubscribe", "list"):
        try:
            if op == "subscribe":
                previous = subscriptions.items.get(req.get("subscription_id",req["id"]))
                if not connected.is_set() and (req.get("discovery") or (previous and previous.get("discovery"))):
                    raise ValueError("MQTT must be connected to change discovery")
                item = subscriptions.add(req)
                if previous and previous.get("discovery") and (not item.get("discovery") or previous["discovery"]["component"] != item["discovery"]["component"]):
                    clear_discovery(previous)
                announce(item)
                with state_lock:
                    state_cache.pop(item["id"],None)
                subscription_view = tuple(subscriptions.items.values())
                reply(req, op, success=True, subscription=item, polling_enabled=poll_enabled)
            elif op == "unsubscribe":
                sid = req.get("subscription_id", req["id"])
                previous = subscriptions.items.get(sid)
                if previous and previous.get("discovery") and not connected.is_set():
                    raise ValueError("MQTT must be connected to remove discovery")
                removed = subscriptions.remove(sid)
                if removed:
                    clear_discovery(previous)
                    with state_lock:
                        state_cache.pop(sid,None)
                subscription_view = tuple(subscriptions.items.values())
                reply(req, op, success=removed, subscription_id=sid)
            else:
                reply(req, op, success=True, subscriptions=list(subscription_view), polling_enabled=poll_enabled)
        except (ValueError, OSError) as exc:
            reject(req, op, "SUBSCRIPTION_ERROR", str(exc) if isinstance(exc, ValueError) else "Persistence failed")
        return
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
    update(last_read_tags=tags)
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
    failures = [x["error"]["message"] for x in output if not x["success"]]
    if any(x["success"] for x in output):
        update(plc_state="partial_read" if failures else "read_ok", last_success=stamp(), last_latency_ms=elapsed, last_error=failures[0] if failures else None)
    else:
        update(plc_state="read_failed", last_latency_ms=elapsed, last_error=failures[0] if failures else "PLC_READ_FAILED")
    if "tag" in req:
        reply(req, op, duration_ms=elapsed, **output[0])
    else:
        reply(req, op, success=all(x["success"] for x in output), results=output, duration_ms=elapsed)

def poll_once():
    global next_connect
    ids = subscriptions.due(time.monotonic())
    if not ids or not connected.is_set():
        return False
    tags = list(dict.fromkeys(subscriptions.items[sid]["tag"] for sid in ids))
    values = {}
    try:
        driver = ensure_plc()
        if any(root_tag(tag) not in driver.tags for tag in tags):
            refresh(driver)
        begin = time.monotonic()
        result = driver.read(*tags)
        result = result if isinstance(result, list) else [result]
        elapsed = round((time.monotonic()-begin)*1000,1)
        if len(result) != len(tags):
            raise RuntimeError("Unexpected PLC response count")
        for tag,item in zip(tags,result):
            ok = bool(item)
            values[tag] = dict(tag=tag,value=item.value if ok else None,
                               type=item.type if ok else None,quality="good" if ok else "bad",
                               success=ok,duration_ms=elapsed)
            if not ok:
                values[tag]["error"] = {"code":"PLC_READ_FAILED","message":str(item.error)[:300]}
            count("reads_ok" if ok else "reads_failed")
        good = sum(x["success"] for x in values.values())
        update(plc_state="read_ok" if good == len(tags) else "partial_read" if good else "read_failed",
               last_latency_ms=elapsed,last_error=next((x["error"]["message"] for x in values.values() if not x["success"]),None))
        if good:
            update(last_success=stamp())
    except Exception as exc:
        log.warning("PLC polling failed: %s",type(exc).__name__)
        close_plc()
        next_connect = max(next_connect,time.monotonic()+cfg["reconnect_delay_seconds"]) if str(exc) != "PLC reconnect cooldown" else next_connect
        update(plc_state="error",last_error=type(exc).__name__)
        count("reads_failed",len(tags))
        values = {tag:dict(tag=tag,value=None,type=None,quality="bad",success=False,
                           error={"code":"PLC_ERROR","message":type(exc).__name__}) for tag in tags}
    now = time.monotonic()
    for sid in ids:
        subscriptions.advance(sid,now)
        tag = subscriptions.items[sid]["tag"]
        data = dict(id=sid,timestamp=stamp(),**values[tag])
        try:
            encoded = json.dumps(data,allow_nan=False,ensure_ascii=False)
            if len(encoded.encode()) > 262144:
                raise ValueError("Value too large")
        except (ValueError,TypeError):
            data = dict(id=sid,tag=tag,timestamp=stamp(),value=None,quality="bad",
                        success=False,error={"code":"RESPONSE_ENCODING","message":"Unsupported or oversized value"})
        with state_lock:
            state_cache[sid] = {"value":str(data.get("value"))[:160], "quality":data["quality"],"timestamp":data["timestamp"]}
        if subscriptions.should_publish(sid,data,now) and connected.is_set():
            sent = client.publish(base+"/state/"+sid,json.dumps(data,allow_nan=False),qos=1,retain=False)
            if sent.rc == mqtt.MQTT_ERR_SUCCESS:
                subscriptions.mark_sent(sid,data,now)
    return True

def worker():
    global next_connect
    while not stop.is_set():
        update(worker_tick=time.monotonic())
        if rediscover.is_set() and connected.is_set():
            rediscover.clear()
            for item in subscription_view:
                announce(item)
            for runtime in subscriptions.runtime.values():
                runtime.update(last=None,sent=0,due=0)
        try:
            queued, op, req = jobs.get(timeout=0.5)
        except queue.Empty:
            if poll_enabled and poll_once():
                stop.wait(cfg['min_request_interval_ms']/1000)
            continue
        try:
            if time.monotonic()-queued > (5 if op=="write" else 120) or (not req.get("_web") and not connected.is_set()):
                reject(req, op, "REQUEST_EXPIRED", "Request expired or MQTT disconnected")
            else:
                process(op, req)
        except Exception as exc:
            # Do not log addresses, credentials or full packet contents.
            log.warning("PLC operation failed: %s", type(exc).__name__)
            if op == "read":
                count("reads_failed")
            elif op == "write":
                count("writes_failed")
            update(plc_state="error", last_error=type(exc).__name__)
            close_plc()
            next_connect = time.monotonic()+cfg["reconnect_delay_seconds"]
            reply(req, op, success=False, quality="bad",
                  error=dict(code="PLC_ERROR", message=type(exc).__name__))
        finally:
            jobs.task_done()
        stop.wait(cfg["min_request_interval_ms"]/1000)
    close_plc()

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def send_data(self, body, status=200, content_type="application/json", download=False, filename=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="' + (filename or "synclogix-diagnostics.json") + '"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path.rstrip("/")
        # Home Assistant Supervisor Ingress only. No published host ports.
        if self.client_address[0] != "172.30.32.2" and not path.endswith("/health"):
            self.send_data({"error":"Forbidden"}, 403)
            return
        if path.endswith("/health"):
            healthy = snapshot()["worker_age_seconds"] < 180
            self.send_data({"healthy":healthy}, 200 if healthy else 503)
        elif path.endswith("/diagnostics") or path.endswith("/export"):
            data = snapshot()
            if path.endswith("/export"):
                data.pop("last_read_tags", None)
                data.pop("last_error", None)
            self.send_data(data, download=path.endswith("/export"))
        elif path.endswith("/node-red-contrib-synclogix-0.9.3.tgz"):
            self.send_data(Path("/app/node-red-contrib-synclogix-0.9.3.tgz").read_bytes(),
                           content_type="application/gzip", download=True,
                           filename="node-red-contrib-synclogix-0.9.3.tgz")
        elif path.endswith("/events"):
            with event_lock:
                self.send_data(list(error_events))
        elif path.endswith("/write-settings"):
            self.send_data({"enabled":cfg.get("write_enabled",False),"readback":cfg.get("write_readback",True),"allowlist":cfg.get("write_allowlist",[])})
        elif path.endswith("/history.csv"):
            with history_lock:
                rows=list(history.rows)
            out=io.StringIO()
            keys=["timestamp","reads_ok","reads_failed","writes_ok","writes_failed","rejected","reconnects","mqtt_disconnects","last_latency_ms","queue_depth","plc_state","mqtt_connected","uptime_seconds"]
            writer=csv.DictWriter(out,fieldnames=keys,extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
            self.send_data(out.getvalue().encode(),content_type="text/csv; charset=utf-8",download=True,filename="synclogix-history.csv")
        elif path.endswith("/history-view"):
            with history_lock:
                self.send_data(list(history.rows))
        elif path.endswith("/history"):
            with history_lock:
                self.send_data(list(history.rows),download=True,filename="synclogix-history.json")
        elif path.endswith("/backup"):
            self.send_data({"schema":1,"version":VERSION,"subscriptions":list(subscription_view),
                "settings":{k:v for k,v in cfg.items() if k not in ("mqtt_password","mqtt_username","write_enabled","write_allowlist","write_readback")}},
                download=True,filename="synclogix-backup.json")
        elif path.endswith("/nodered-read.json"):
            self.send_data(Path("/app/nodered-read.json").read_bytes(), content_type="application/json")
        elif path.endswith("/subscriptions"):
            with state_lock:
                live = dict(state_cache)
            self.send_data({"polling_enabled":poll_enabled,"subscriptions":list(subscription_view),"live":live})
        elif path.endswith("/settings"):
            self.send_data({"base_topic":base,"write_enabled":cfg.get("write_enabled",False),"discovery_prefix":discovery_prefix,"polling_enabled":poll_enabled})
        elif path.endswith("/catalog"):
            args = parse_qs(parsed.query)
            q = args.get("q", [""])[0][:160].casefold()
            try:
                offset, limit = page({"offset":int(args.get("offset",["0"])[0]),"limit":100})
            except ValueError:
                self.send_data({"error":"Invalid offset"}, 400)
                return
            roots, children = catalog
            parent = args.get("parent", [""])[0]
            rows = children.get(parent, []) if parent else roots
            rows = [r for r in rows if q in r["name"].casefold() or q in r["type"].casefold() or q in r["kind"].casefold()]
            name_filter = args.get("name", [""])[0][:160].casefold().strip()
            type_filter = args.get("type", [""])[0][:160].casefold().strip()
            rows = [r for r in rows if name_filter in r["name"].casefold() and (type_filter in r["type"].casefold() or type_filter in r["kind"].casefold())]
            self.send_data({"total":len(rows),"offset":offset,"tags":[r["name"] for r in rows[offset:offset+limit]],"entries":rows[offset:offset+limit]})
        elif path.endswith("/result"):
            key = parse_qs(parsed.query).get("id",[""])[0]
            with web_lock:
                result = web_results.get(key)
            self.send_data(result if result is not None else {"error":"Unknown or expired request"},
                           200 if result is not None else 404)
        else:
            self.send_data(HTML.encode(), content_type="text/html; charset=utf-8")

    def do_POST(self):
        if self.client_address[0] != "172.30.32.2":
            self.send_data({"error":"Forbidden"}, 403)
            return
        if not self.path.rstrip("/").endswith("/command") or self.headers.get("X-SyncLogix-Request") != "1":
            self.send_data({"error":"Invalid request"}, 400)
            return
        try:
            length = int(self.headers.get("Content-Length","0"))
            if not 0 < length <= 65536 or self.headers.get_content_type() != "application/json":
                raise ValueError("Invalid request size or content type")
            req = json.loads(self.rfile.read(length))
            if not isinstance(req, dict):
                raise ValueError("Expected object")
            op = req.pop("operation", "read")
            if op not in ("read","tags","refresh","subscribe","unsubscribe","list","restore"):
                raise ValueError("Unsupported operation")
            if op == "read":
                read_tags(req)
            if op == "tags":
                page(req)
            key = "web_" + uuid4().hex
            req.update(id=key, _web=True)
            with web_lock:
                if len(web_results) >= 32:
                    completed = next((k for k,v in web_results.items() if not v.get("pending")), None)
                    if completed is None:
                        raise queue.Full
                    web_results.pop(completed)
                web_results[key] = {"pending":True,"id":key}
            try:
                jobs.put_nowait((time.monotonic(), op, req))
            except queue.Full:
                with web_lock:
                    web_results.pop(key,None)
                raise
            self.send_data({"id":key},202)
        except queue.Full:
            self.send_data({"error":"Queue full"},429)
        except (ValueError,TypeError):
            self.send_data({"error":"Invalid command or tag"},400)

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
log.info("SyncLogix %s started; write enabled=%s", VERSION,cfg.get("write_enabled",False))
try:
    last_sample=0
    while not stop.wait(10):
        s=snapshot()
        publish(base + "/diagnostics",s)
        if time.monotonic()-last_sample>=60:
            last_sample=time.monotonic()
            try:
                with history_lock:
                    history.add(s)
            except OSError:
                log.warning("Diagnostic history save failed")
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
