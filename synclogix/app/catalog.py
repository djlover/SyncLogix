"""Bounded metadata-only catalog derived from pycomm3 definitions."""
def describe(name, definition):
    dt = definition.get("data_type")
    structured = definition.get("tag_type") == "struct" or isinstance(dt, dict)
    dtype = (dt.get("name") if isinstance(dt, dict) else dt) or definition.get("data_type_name") or "Unknown"
    dims = definition.get("dimensions") or []
    if not isinstance(dims, (list, tuple)):
        dims = [dims]
    dims = [n for n in dims if type(n) is int and n > 0]
    if not dims and type(definition.get("array")) is int and definition["array"] > 0:
        dims = [definition["array"]]
    members = dt.get("internal_tags", {}) if isinstance(dt, dict) else {}
    names = dt.get("attributes", list(members)) if isinstance(dt, dict) else []
    return {"name": name, "type": str(dtype), "kind": "STRUCT" if structured else "ATOMIC",
            "dimensions": dims, "expandable": bool(names) and not dims}

def build_catalog(tags):
    roots = []
    children = {}
    for name, definition in sorted(tags.items()):
        roots.append(describe(name, definition))
        if len(children) >= 5000:
            continue
        def walk(path, item, depth):
            if depth >= 8 or len(children) >= 5000:
                return
            row = describe(path, item)
            if not row["expandable"]:
                return
            dt = item.get("data_type")
            if not isinstance(dt, dict):
                return
            members = dt.get("internal_tags", {})
            names = dt.get("attributes", list(members))
            if not isinstance(members, dict):
                return
            rows = []
            children[path] = rows
            for key in list(names)[:1000]:
                if key not in members or not isinstance(members[key], dict):
                    continue
                full = path + "." + key
                child = describe(full, members[key])
                rows.append(child)
                walk(full, members[key], depth + 1)
        walk(name, definition, 0)
    return tuple(roots), children
