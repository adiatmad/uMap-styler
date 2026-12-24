"""Edit, join and describe the places of a uMap layer. No screen here, so everything can be tested."""
import copy
import csv
import io
import itertools
import json
import re

import pandas as pd
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

ROW = "_row"  # connects a line in Excel with its place
STYLE = "_umap_options"


# --- reading ---

def _separator(text):
    """The sign that gives the most rows the same number of columns. A comma can also be part of a heading or a number."""
    def fit(separator):
        try:
            sizes = [len(row) for row in itertools.islice(csv.reader(io.StringIO(text), delimiter=separator), 30) if row]
        except csv.Error:
            return 0, 0
        return sum(size == sizes[0] > 1 for size in sizes), sizes[0] if sizes else 0
    return max(",;\t", key=fit)


def read_table(name, data):
    """A CSV or Excel file as text, exactly as written: 0812 stays 0812 and N/A stays N/A."""
    if name.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(io.BytesIO(data), dtype=str, keep_default_na=False).fillna("")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return pd.read_csv(io.StringIO(text), sep=_separator(text), dtype=str, keep_default_na=False)


def _find(columns, names):
    return next((c for c in columns if str(c).strip().lower() in names), None)


def _layer_name(part, number):
    # uMap 3 writes "properties". Older maps have the other two.
    name = next((part[k]["name"] for k in ("properties", STYLE, "_storage") if (part.get(k) or {}).get("name")), "Layer without a name")
    return f"{number}. {name}"


def _parts(content):
    """All layers of a full backup in the order of the file. uMap can keep layers inside a layer."""
    for part in content.get("layers") or []:
        yield part
        yield from _parts(part)


def layers_in(name, data):
    """The layers in a full backup from uMap, as {name: number of places}. Empty for every other file."""
    if not name.lower().endswith((".umap", ".json", ".geojson")):
        return {}
    try:
        content = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    if not isinstance(content, dict) or content.get("type") != "umap":
        return {}
    return {_layer_name(part, i): len(part.get("features") or []) for i, part in enumerate(_parts(content), 1)}


def read_layer(name, data, only=None):
    """The places of a GeoJSON file, or of a table with latitude and longitude. A full backup needs the name of one layer."""
    if not name.lower().endswith((".csv", ".xlsx", ".xls")):
        try:
            content = json.loads(data.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ValueError(f"{name} is not a GeoJSON file.") from None
        if isinstance(content, dict) and content.get("type") == "umap":
            return [f for i, part in enumerate(_parts(content), 1) if only in (None, _layer_name(part, i)) for f in part.get("features") or []]
        if isinstance(content, dict) and content.get("type") == "Feature":
            return [content]
        if not isinstance(content, dict) or not isinstance(content.get("features"), list):
            raise ValueError(f"{name} has no places. Export the layer from uMap as GeoJSON.")
        return content["features"]
    table = read_table(name, data)
    lat, lon = _find(table, ("lat", "latitude", "lintang", "y")), _find(table, ("lon", "lng", "long", "longitude", "bujur", "x"))
    if lat is None or lon is None:
        raise ValueError(f"{name} needs a latitude and a longitude column to become a map layer.")
    places = []
    for _, line in table.iterrows():
        try:
            point = [float(str(line[lon]).replace(",", ".")), float(str(line[lat]).replace(",", "."))]
            possible = abs(point[0]) <= 180 and abs(point[1]) <= 90
        except ValueError:
            possible = False
        places.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": point} if possible else None,
                       "properties": {c: v for c, v in line.items() if c not in (lat, lon) and v != ""}})
    return places


def combine(layers):
    """Puts several layers together. uMap needs different ids, so an id that appears again is left out."""
    seen, out = set(), []
    for feature in (f for layer in layers for f in layer):
        feature = copy.deepcopy(feature)
        if feature.get("id") in seen:
            del feature["id"]
        elif feature.get("id") is not None:
            seen.add(feature["id"])
        out.append(feature)
    return out


# --- the table ---

def _is_plain(value):
    return not isinstance(value, (dict, list))


def to_table(features):
    """One line for each place. Styles and other nested values stay out, they are not text."""
    columns = list(dict.fromkeys(k for f in features for k, v in (f.get("properties") or {}).items() if _is_plain(v)))
    rows = [{c: _show((f.get("properties") or {}).get(c)) for c in columns} for f in features]
    return pd.DataFrame(rows, columns=columns, index=range(1, len(features) + 1), dtype=object)


def _show(value):
    if value is None or not _is_plain(value):
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _typed(text, before):
    """Keeps a number a number, when the new text is one too."""
    if isinstance(before, bool):
        return {"true": True, "false": False}.get(text.strip().lower(), text)
    if isinstance(before, (int, float)):
        try:
            number = float(text)
            return int(number) if number.is_integer() and "." not in text else number
        except ValueError:
            return text
    return text


def apply_table(features, table):
    """Writes only what is different from before. Everything else stays exactly as it was."""
    out, changed = copy.deepcopy(features), 0
    before = to_table(features)
    for number, line in table.iterrows():
        if number not in before.index:
            continue
        properties = out[number - 1].get("properties") or {}
        for column, text in line.items():
            text = "" if text is None or (isinstance(text, float) and pd.isna(text)) else str(text)
            old = before.at[number, column] if column in before else ""
            if text in (old, _excel_text(old)):
                continue
            changed += 1
            out[number - 1]["properties"] = properties
            if text == "":
                properties.pop(column, None)
            else:
                properties[column] = _typed(text, properties.get(column))
    return out, changed


def _excel_text(text):
    """Excel can't store control characters, and it has one kind of line break."""
    return ILLEGAL_CHARACTERS_RE.sub("", re.sub("\r\n?", "\n", text))


def excel_of(features):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        to_table(features).map(_excel_text).to_excel(writer, index_label=ROW)
        for cell in (c for line in writer.book.active for c in line if c.data_type == "f"):
            cell.data_type = "s"  # "=1+1" is a text here, not a formula
    return buffer.getvalue()


def table_from_excel(name, data):
    table = read_table(name, data)
    if ROW not in table:
        raise ValueError(f"The column {ROW} is missing. It connects each line with its place on the map.")
    rows = pd.to_numeric(table[ROW], errors="coerce")
    if rows.isna().any() or rows.duplicated().any():
        raise ValueError(f"The column {ROW} has an empty or repeated number. Each place needs its own number.")
    return table.drop(columns=ROW).set_index(rows.astype(int))


# --- join ---

def _key(value):
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def join(features, table, own, other, replace=False):
    """Adds the columns of a table to the places that have the same key. Never adds or removes a place."""
    lines, twice = {}, []
    for _, line in table.iterrows():
        key = _key(line[other])
        if not key:
            continue
        if key in lines:
            twice.append(str(line[other]).strip())
        else:
            lines[key] = line
    out, missing, used, kept = copy.deepcopy(features), [], set(), 0
    for number, feature in enumerate(out, 1):
        properties = feature.setdefault("properties", {}) or {}
        value = _show(properties.get(own))
        line = lines.get(_key(value))
        if line is None:
            missing.append(value or f"place {number}")
            continue
        used.add(_key(value))
        for column, text in line.items():
            if column == other or text == "" or (column == own):
                continue
            if properties.get(column) not in (None, "") and not replace:
                kept += _show(properties[column]) != text
                continue
            properties[column] = _typed(text, properties.get(column))
        feature["properties"] = properties
    unused = [str(lines[k][other]).strip() for k in lines if k not in used]
    return out, {"matched": len(out) - len(missing), "missing": missing, "twice": sorted(set(twice)), "unused": unused, "kept": kept}


# --- text like "Nama: Pura | Kapasitas: 200" ---

def pipe_columns(features):
    """Columns where most texts look like "name: value | name: value"."""
    table = to_table(features)
    looks = lambda text: "|" in text and all(":" in part for part in text.split("|") if part.strip())
    return [c for c in table if (filled := table[c][table[c] != ""]).size and filled.map(looks).mean() > .5]


def split_pipes(features, column):
    """Turns that text into columns. The original text stays, and existing values are not replaced."""
    out = copy.deepcopy(features)
    for feature in out:
        properties = feature.get("properties") or {}
        for part in _show(properties.get(column)).split("|"):
            name, colon, value = part.partition(":")
            if colon and name.strip() and value.strip() and properties.get(name.strip()) in (None, ""):
                properties[name.strip()] = value.strip()
        feature["properties"] = properties
    return out


# --- pop-up ---

# uMap reads these signs in a name as part of the template: {a|b} is a choice and {a.b} looks inside a.
UNUSABLE = re.compile(r"[{}/|.\-]+")


def usable(name):
    return re.sub(r"\s+", " ", UNUSABLE.sub(" ", str(name))).strip() or "field"


def rename_unusable(features, fields):
    """New names for the chosen fields that uMap can't read in a template."""
    taken = set(to_table(features).columns)
    names = {}
    for field in fields:
        if usable(field) == field:
            continue
        new, number = usable(field), 2
        while new in taken:
            new, number = f"{usable(field)} {number}", number + 1
        taken.add(new)
        names[field] = new
    out = copy.deepcopy(features)
    for feature in out:
        feature["properties"] = {names.get(k, k): v for k, v in (feature.get("properties") or {}).items()}
    return out, names


def template(title, fields, photo=None, labels=None):
    """uMap's own format: # is a heading, ** is bold, {{address}} is a picture."""
    labels = labels or {}
    parts = [f"# {{{title}}}"] if title else []
    if photo:
        parts.append(f"{{{{{{{photo}}}}}}}")
    parts += [f"**{labels.get(f) or f}:** {{{f}}}" for f in fields]
    return "\n".join(parts)


def describe(properties, fields, photo=None, labels=None):
    """The same text for one place, without its empty fields."""
    labels = labels or {}
    value = lambda f: _show((properties or {}).get(f)).strip()
    parts = [f"{{{{{value(photo)}}}}}"] if photo and value(photo) else []
    parts += [f"**{labels.get(f) or f}:** {value(f)}" for f in fields if value(f)]
    return "\n".join(parts)


def write_descriptions(features, title, fields, photo=None, labels=None):
    """For uMap's standard pop-up, which shows name and description."""
    out = copy.deepcopy(features)
    for feature, original in zip(out, features):
        properties = feature.get("properties") or {}
        properties["description"] = describe(original.get("properties"), fields, photo, labels)
        if title and _show(properties.get(title)):
            properties["name"] = properties[title]
        feature["properties"] = properties
    return out


def replaced(before, after):
    """How many texts of each column are different now. Empty cells that got a text don't count."""
    count = {}
    for old, new in zip(before, after):
        new = new.get("properties") or {}
        for column, value in (old.get("properties") or {}).items():
            if _show(value) and _show(value) != _show(new.get(column)):
                count[column] = count.get(column, 0) + 1
    return count


# --- result ---

def without_place(features):
    """Numbers of the places that would not show up on the map."""
    shape = lambda f: f.get("geometry") or {}
    return [i for i, f in enumerate(features, 1) if not (shape(f).get("coordinates") or shape(f).get("geometries"))]


def geojson_of(features):
    return json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, indent=1).encode("utf-8")
