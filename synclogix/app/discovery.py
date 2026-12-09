import hashlib
import math

def validate_discovery(value):
    if value is None:
        return None
    if not isinstance(value, dict) or type(value.get("enabled", False)) is not bool:
        raise ValueError("Invalid discovery configuration")
    if not value.get("enabled"):
        return None
    component = value.get("component", "sensor")
    if component not in ("sensor", "binary_sensor"):
        raise ValueError("Unsupported discovery component")
    out = {"enabled": True, "component": component}
    for key in ("name", "device_class", "unit_of_measurement", "state_class"):
        v = value.get(key, "")
        if not isinstance(v, str) or len(v) > 120 or any(ord(c)<32 for c in v):
            raise ValueError("Invalid discovery field: "+key)
        if v:
            out[key] = v
    if component == "binary_sensor" and ("unit_of_measurement" in out or "state_class" in out):
        raise ValueError("Binary sensors cannot have units or state_class")
    if out.get("state_class") not in (None, "measurement", "total", "total_increasing"):
        raise ValueError("Invalid state_class")
    return out

def key_for(base, client_id):
    return hashlib.sha256((base+"|"+client_id).encode()).hexdigest()[:12]

def config_topic(prefix, base, client_id, sid, component):
    return f"{prefix}/{component}/synclogix_{key_for(base,client_id)}/{sid}/config"

def config_payload(base, client_id, item):
    d = item["discovery"]
    sid = item["id"]
    key = key_for(base,client_id)
    topic = base+"/state/"+sid
    valid = "value_json.quality == 'good' and value_json.success == true and "
    if d["component"] == "binary_sensor":
        condition = valid+"(value_json.value is boolean or (value_json.value is number and value_json.value in [0,1]))"
        template = "{{ 'ON' if value_json.value == true or value_json.value == 1 else 'OFF' }}"
    else:
        condition = valid+"(value_json.value is string or (value_json.value is number and value_json.value is not boolean))"
        if d.get("unit_of_measurement") or d.get("state_class") or d.get("device_class") in ("temperature","humidity","power","energy","pressure","voltage","current"):
            condition = valid+"(value_json.value is number and value_json.value is not boolean)"
        template = "{{ value_json.value if value_json.quality == 'good' else none }}"
    out = dict(name=d.get("name",sid),unique_id=f"synclogix_{key}_{sid}",
               state_topic=topic,value_template=template,
               availability=[{"topic":base+"/status","payload_available":"online","payload_not_available":"offline"},
                             {"topic":topic,"value_template":"{{ 'online' if "+condition+" else 'offline' }}","payload_available":"online","payload_not_available":"offline"}],
               availability_mode="all",
               expire_after=math.ceil(max(item["interval_ms"]/1000,item["heartbeat_seconds"])*3)+10,
               device={"identifiers":["synclogix_"+key],"name":"SyncLogix","manufacturer":"SyncLogix","model":"CIP MQTT Gateway"})
    for k in ("device_class","unit_of_measurement","state_class"):
        if k in d:
            out[k]=d[k]
    if d["component"] == "binary_sensor":
        out.update(payload_on="ON",payload_off="OFF")
    return out
