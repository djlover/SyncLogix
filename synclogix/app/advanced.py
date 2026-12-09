import json
import math
import struct
import os
from collections import deque
from pathlib import Path
from protocol import validate_tag, stamp
from subscriptions import validate

def validate_write(req, cfg):
    if not cfg.get("write_enabled", False):
        raise ValueError("WRITE_DISABLED")
    tag = validate_tag(req.get("tag"))
    if tag not in cfg.get("write_allowlist", []) or "[" in tag or "{" in tag or ":" in tag:
        raise ValueError("TAG_NOT_ALLOWED")
    if req.get("confirm") is not True:
        raise ValueError("CONFIRM_REQUIRED")
    v = req.get("value")
    if type(v) not in (bool,int,float) or (type(v) is float and not math.isfinite(v)):
        raise ValueError("INVALID_SCALAR")
    return tag,v

def check_type(dtype,v):
    bounds={"SINT":(-128,127),"INT":(-32768,32767),"DINT":(-2147483648,2147483647),"LINT":(-9223372036854775808,9223372036854775807)}
    if dtype=="BOOL":
        return type(v) is bool
    if dtype in bounds:
        return type(v) is int and bounds[dtype][0]<=v<=bounds[dtype][1]
    if dtype=="REAL":
        return type(v) in (int,float) and abs(v)<=3.402823466e38
    return False

def restore_items(data):
    if not isinstance(data,dict) or data.get("schema")!=1:
        raise ValueError("Unsupported backup")
    rows=data.get("subscriptions")
    if not isinstance(rows,list) or len(rows)>32:
        raise ValueError("Invalid subscriptions")
    out={}
    for raw in rows:
        if not isinstance(raw,dict):
            raise ValueError("Invalid subscription")
        item=validate(raw)
        if item["id"] in out:
            raise ValueError("Duplicate subscription")
        item["persist"]=True
        out[item["id"]]=item
    return out

class History:
    def __init__(self,path):
        self.path=Path(path)
        self.rows=deque(maxlen=10080)
        try:
            if self.path.stat().st_size<12000000:
                rows=json.loads(self.path.read_text())
                if isinstance(rows,list):
                    self.rows.extend(x for x in rows[-10080:] if isinstance(x,dict))
        except (OSError,ValueError):
            pass
    def add(self,s):
        keys=("timestamp","reads_ok","reads_failed","writes_ok","writes_failed","rejected","reconnects","mqtt_disconnects","last_latency_ms","queue_depth","plc_state","mqtt_connected","uptime_seconds")
        self.rows.append({k:s.get(k) for k in keys})
        tmp=self.path.with_suffix(".tmp")
        with open(tmp,"w") as f:
            json.dump(list(self.rows),f,allow_nan=False)
        os.replace(tmp,self.path)

def write_matches(dtype, requested, observed):
    if dtype == "REAL":
        try:
            return float(observed) == struct.unpack("<f", struct.pack("<f", requested))[0]
        except (OverflowError, TypeError, ValueError, struct.error):
            return False
    return type(observed) is type(requested) and observed == requested

WRITE_ERRORS = {
    "WRITE_DISABLED":"Scrittura disabilitata",
    "TAG_NOT_ALLOWED":"TAG non autorizzato o sintassi esclusa",
    "CONFIRM_REQUIRED":"Conferma booleana obbligatoria",
    "INVALID_SCALAR":"Valore non scalare o non finito",
    "WRITE_RATE_LIMIT":"Attendere almeno 2 secondi",
    "DUPLICATE_WRITE":"ID scrittura duplicato",
    "TYPE_CHECK_FAILED":"Tipo incompatibile o valore fuori range",
}
