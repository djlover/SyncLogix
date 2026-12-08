import json
import re
from datetime import datetime, timezone

ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
TAG = re.compile(r"[A-Za-z_][A-Za-z0-9_:]*(?:\[[0-9,]+\]|\.[A-Za-z0-9_]+)* (?:\{[1-9][0-9]{0,2}\})?\Z".replace(" ", ""))

def stamp():
    return datetime.now(timezone.utc).isoformat()

def validate_tag(tag):
    if not isinstance(tag, str) or len(tag) > 160 or not TAG.fullmatch(tag):
        raise ValueError("Invalid tag syntax")
    if "{" in tag and int(tag.rsplit("{", 1)[1][:-1]) > 100:
        raise ValueError("Array count exceeds 100")
    return tag

def decode(raw):
    if len(raw) > 8192:
        raise ValueError("Request too large")
    obj = json.loads(raw)
    if not isinstance(obj, dict) or not valid_id(obj.get("id")):
        raise ValueError("Invalid request id")
    return obj

def valid_id(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None

def read_tags(obj):
    if ("tag" in obj) == ("tags" in obj):
        raise ValueError("Provide tag or tags, not both")
    tags = [obj["tag"]] if "tag" in obj else obj["tags"]
    if not isinstance(tags, list) or not 1 <= len(tags) <= 20:
        raise ValueError("Provide 1 to 20 tags")
    return [validate_tag(t) for t in tags]

def page(obj):
    offset, limit = obj.get("offset", 0), obj.get("limit", 100)
    if type(offset) is not int or type(limit) is not int or offset < 0 or not 1 <= limit <= 200:
        raise ValueError("Invalid pagination")
    return offset, limit
