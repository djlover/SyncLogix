import json
import os
from pathlib import Path
from protocol import validate_tag, valid_id
from discovery import validate_discovery

def validate(req):
    sid = req.get("subscription_id", req.get("id"))
    if not valid_id(sid):
        raise ValueError("Invalid subscription id")
    tag = validate_tag(req.get("tag"))
    interval = req.get("interval_ms", 5000)
    heartbeat = req.get("heartbeat_seconds", 30)
    change = req.get("publish_on_change", True)
    persist = req.get("persist", True)
    if type(interval) is not int or not 5000 <= interval <= 3600000:
        raise ValueError("interval_ms must be 5000..3600000")
    if type(heartbeat) is not int or not 5 <= heartbeat <= 3600:
        raise ValueError("heartbeat_seconds must be 5..3600")
    if type(change) is not bool or type(persist) is not bool:
        raise ValueError("Expected boolean flags")
    return dict(id=sid, tag=tag, interval_ms=interval, heartbeat_seconds=heartbeat,
                publish_on_change=change, persist=persist, discovery=validate_discovery(req.get('discovery')))

class Subscriptions:
    def __init__(self, path):
        self.path = Path(path)
        self.items = {}
        self.runtime = {}
        if self.path.exists():
            if self.path.stat().st_size > 65536:
                raise ValueError("Subscription file too large")
            raw = json.loads(self.path.read_text())
            if not isinstance(raw, list) or len(raw) > 32:
                raise ValueError("Invalid subscription file")
            for row in raw:
                item = validate(row)
                if item["persist"]:
                    self.items[item["id"]] = item
                    self.runtime[item["id"]] = dict(due=0,last=None,sent=0)

    def save(self, items):
        temp = self.path.with_suffix(".tmp")
        with open(temp,"w") as f:
            os.chmod(temp,0o600)
            json.dump([x for x in items.values() if x["persist"]],f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,self.path)

    def add(self,req):
        row = validate(req)
        sid = row["id"]
        if sid not in self.items and len(self.items) >= 32:
            raise ValueError("Subscription limit reached")
        items = dict(self.items)
        items[sid] = row
        self.save(items)
        self.items = items
        self.runtime[sid] = dict(due=0,last=None,sent=0)
        return row

    def remove(self,sid):
        if not valid_id(sid):
            raise ValueError("Invalid subscription id")
        if sid not in self.items:
            return False
        items = dict(self.items)
        del items[sid]
        self.save(items)
        self.items = items
        self.runtime.pop(sid,None)
        return True

    def due(self,now):
        return sorted((s for s in self.items if self.runtime[s]["due"] <= now),
                      key=lambda s:self.runtime[s]["due"])[:20]

    def advance(self,sid,now):
        self.runtime[sid]["due"] = now+self.items[sid]["interval_ms"]/1000

    def key(self,data):
        return json.dumps([data.get("quality"),data.get("value"),data.get("error")],
                          sort_keys=True,allow_nan=False)

    def should_publish(self,sid,data,now):
        r,item = self.runtime[sid],self.items[sid]
        return not item["publish_on_change"] or r["last"] != self.key(data) or now-r["sent"] >= item["heartbeat_seconds"]

    def mark_sent(self,sid,data,now):
        self.runtime[sid].update(last=self.key(data),sent=now)
