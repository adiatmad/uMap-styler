"""uMap Styler: prepare a layer for uMap, or review reports from ChatMap. The layer functions are in layer.py."""
import copy
import hashlib
import json
import re
import sys

import pandas as pd
import streamlit as st

import layer

WORKSPACES = ["Prepare a map layer", "Review ChatMap reports", "Prepare map for uMap", "ChatMap guide"]
EXAMPLE = json.dumps({"type": "FeatureCollection", "features": [
    {"type": "Feature", "geometry": {"type": "Point", "coordinates": [115.59, -8.27]}, "properties": {"name": "Example field", "type": "Assembly point", "capacity": 350, "contact": "0812 000 000", "_umap_options": {"color": "#FFD600"}}},
    {"type": "Feature", "geometry": {"type": "Point", "coordinates": [115.6, -8.28]}, "properties": {"name": "Example school", "type": "Assembly point", "capacity": 80}},
    {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[115.58, -8.29], [115.59, -8.27]]}, "properties": {"name": "Example road", "type": "Evacuation route", "condition": "Good, 5 m wide"}},
]}).encode()

st.set_page_config(page_title="uMap Styler", layout="wide")
st.markdown(
    """
    <style>
    .umap-stepcard {display: flex; gap: 1rem; max-width: 75ch; padding: .8rem 0; border-top: 1px solid rgba(128,128,128,.35);}
    .umap-stepnum, .umap-steptitle, .umap-term-name {font-weight: 700;}
    .umap-stepcard p, .umap-term p {margin: .25rem 0 0;}
    .umap-term {margin-bottom: .9rem; max-width: 60ch;}
    @media (max-width: 700px) {.umap-stepcard {gap: .6rem;}}
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    active_workspace = st.radio("What do you want to do?", WORKSPACES, captions=[
        "Edit places, add a list, design the pop-up", "Check and correct reports", "Download the approved reports", "How the ChatMap review works"])
    sidebar_records = st.session_state.get("chatmap_review_records") or {}
    if sidebar_records:
        sidebar_approved = sum(1 for rec in sidebar_records.values() if rec.get("status") == "Verified")
        st.caption(f"ChatMap: {len(sidebar_records)} reports loaded, {sidebar_approved} approved for the map.")
    if active_workspace != WORKSPACES[0]:
        st.caption("Only verified, conflict-free records are included in the ChatMap export. You import the file into uMap yourself; nothing is auto-published.")


def render_guide_step(step_number, title, paragraphs):
    """Render one numbered guide step as a styled card (author-controlled rich text)."""
    body = "".join(f"<p>{paragraph}</p>" for paragraph in paragraphs)
    st.markdown(
        '<div class="umap-stepcard">'
        f'<div class="umap-stepnum">{step_number}</div>'
        f'<div><div class="umap-steptitle">{title}</div>{body}</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def render_term_cards(items):
    """Render glossary terms as a two-column grid of small cards."""
    term_columns = st.columns(2)
    for index, (term, meaning) in enumerate(items):
        with term_columns[index % 2]:
            st.markdown(
                f'<div class="umap-term"><span class="umap-term-name">{term}</span>'
                f'<p>{meaning}</p></div>',
                unsafe_allow_html=True,
            )


def keep(features, note=None):
    """Saves a finished step. A new number makes the table start from these values."""
    st.session_state.places = features
    st.session_state.version = st.session_state.get("version", 0) + 1
    st.session_state.note = note
    st.rerun()


def open_files():
    """The places from the chosen files. Reads them again only when the files change."""
    uploads = st.file_uploader("Map from uMap (.umap or .geojson), or a table with coordinates (.csv or .xlsx)", type=["geojson", "json", "umap", "csv", "xlsx"], accept_multiple_files=True,
                               help="Several files become one layer.")
    if not uploads and not st.session_state.get("example"):
        st.markdown("1. In uMap, open the map, select **Share and download**, then **full backup**. The file has all layers, and you choose one here.\n"
                    "2. Choose the file here. Edit the places, add a list from Excel if you have one, and design the pop-up.\n"
                    "3. Download the new file and import it into uMap.")
        if st.button("Try it with three example places"):
            st.session_state.example = True
            st.rerun()
        return False
    if uploads:
        st.session_state.example = False
    files = [(u.name, u.getvalue()) for u in uploads] or [("example.geojson", EXAMPLE)]
    only = {}
    for number, (name, data) in enumerate(files):
        inside = layer.layers_in(name, data)
        if inside:
            only[number] = st.selectbox(f"Layer in {name}", list(inside), format_func=lambda n, inside=inside: f"{n} ({inside[n]} places)", key=f"layer{number}{name}",
                                        help="You change one layer at a time, so the layers of your map stay separate. Download your result before you choose another layer.")
    chosen = hashlib.sha256(b"".join(name.encode() + data for name, data in files) + repr(only).encode()).hexdigest()
    if st.session_state.get("chosen") != chosen:
        try:
            places = layer.combine([layer.read_layer(name, data, only.get(i)) for i, (name, data) in enumerate(files)])
        except ValueError as error:
            st.error(str(error))
            return False
        if not places:
            st.error("There are no places in this layer." if only else "There are no places in this file.")
            return False
        st.session_state.chosen, st.session_state.original = chosen, places
        st.session_state.joined = None
        keep(places)
    return True


def edit_places():
    """The table. Returns the places with all edits so far."""
    places, version = st.session_state.places, st.session_state.version
    table = layer.to_table(places)
    st.header("1. Edit the places")
    if st.session_state.get("note"):
        st.success(st.session_state.note)
    st.write(f"{len(places)} places. Select a cell to change it. An empty cell removes the value.")
    edited = st.data_editor(table, key=f"table{version}", width="stretch", num_rows="fixed", height=min(420, 38 + 35 * len(table)))
    try:
        places, changed = layer.apply_table(places, edited)
    except (KeyError, TypeError):
        st.error("This table doesn’t fit the places. Select **Undo all changes** and try again.")
        changed = 0
    for column in layer.pipe_columns(places):
        if st.button(f"Split “{column}” into columns", help="For text such as “Name: Temple | Capacity: 200”. The original text stays."):
            keep(layer.split_pipes(places, column), f"The parts of “{column}” are columns now.")
    with st.expander("Add a column, use Excel, or undo"):
        name, add = st.columns([3, 1], vertical_alignment="bottom")
        new = name.text_input("Name of the new column", key=f"new{version}").strip()
        if add.button("Add column", disabled=not new, width="stretch"):
            if new in table:
                st.warning(f"There is already a column “{new}”.")
            else:
                places = copy.deepcopy(places)
                # A column exists as soon as one place has it. An empty text shows it without a value.
                places[0].setdefault("properties", {})[new] = ""
                keep(places)
        st.download_button("Download the table for Excel", layer.excel_of(places), "places.xlsx", help="Don’t change the column _row. It connects each line with its place.")
        back = st.file_uploader("Bring the Excel file back", type=["xlsx", "csv"], key=f"back{version}")
        if back and st.button("Use this file"):
            try:
                places, count = layer.apply_table(places, layer.table_from_excel(back.name, back.getvalue()))
                keep(places, f"{values(count)}.")
            except ValueError as error:
                st.error(str(error))
        if st.button("Undo all changes"):
            st.session_state.joined = None
            keep(st.session_state.original)
    if changed:
        st.caption(f"{values(changed)} in the table.")
    return places


def values(count):
    return f"{count} value{'' if count == 1 else 's'} changed"


def names_of(items, limit=8):
    return ", ".join(items[:limit]) + (f" and {len(items) - limit} more" if len(items) > limit else "")


def add_list(places):
    st.header("2. Add a list")
    st.write("Optional. For example an Excel list with the capacity of each assembly point.")
    result = st.session_state.get("joined")
    if result:
        st.success(f"{result['matched']} of {len(places)} places found in the list.")
        for key, text in (("missing", "Not in the list: "), ("unused", "In the list, but not on the map: "), ("twice", "More than once in the list, the first line was used: ")):
            if result[key]:
                st.warning(text + names_of(result[key]))
        if result["kept"]:
            st.info(f"{result['kept']} values were different in the list. The map kept its own.")
    upload = st.file_uploader("List (.csv or .xlsx)", type=["csv", "xlsx"], key=f"list{st.session_state.version}")
    if not upload:
        return
    try:
        table = layer.read_table(upload.name, upload.getvalue())
    except Exception:
        st.error("This list could not be read. Save it as .xlsx or .csv and try again.")
        return
    own = list(layer.to_table(places).columns)
    other = [str(c) for c in table.columns]
    table.columns = other
    if not own or not other:
        st.error("There is no column to compare.")
        return
    same = next((c for c in own if c.casefold() in [o.casefold() for o in other]), own[0])
    left, right = st.columns(2)
    key = left.selectbox("Column on the map", own, index=own.index(same))
    match = right.selectbox("The same thing in the list", other, index=next((i for i, o in enumerate(other) if o.casefold() == key.casefold()), 0))
    replace = st.checkbox("Replace values that the map already has")
    st.caption("Capitals and extra spaces don’t matter. No place is added or removed.")
    if st.button("Add the list", type="primary"):
        places, st.session_state.joined = layer.join(places, table, key, match, replace)
        keep(places)


def design_popup(places):
    """Asks what the pop-up shows, next to the pop-up of a real place."""
    st.header("3. Design the pop-up")
    table = layer.to_table(places)
    columns = list(table.columns)
    if not columns:
        st.info("The places have no values yet. Add a column above.")
        return None
    left, right = st.columns(2, gap="large")
    with left:
        title = st.selectbox("Title", columns, index=columns.index("name") if "name" in columns else 0)
        web = [c for c in columns if table[c].str.match(r"https?://").any()]
        picture = next((i for i, c in enumerate(web, 1) if re.search(r"photo|foto|image|gambar|picture", c, re.I)), 0)
        photo = st.selectbox("Photo", [None, *web], index=picture, format_func=lambda c: c or "No photo", help="A column with web addresses of pictures.") if web else None
        choices = [c for c in columns if c not in (title, photo)]
        fields = st.multiselect("Fields, in this order", choices, default=[c for c in choices if c != "description"][:6])
        labels = {}
        with st.expander("Change the labels"):
            for field in fields:
                labels[field] = st.text_input(field, field, key=f"label_{field}")
    with right:
        shown = st.selectbox("Pop-up of", range(len(places)), format_func=lambda i: table.iloc[i][title] or f"Place {i + 1}")
        with st.container(border=True):
            properties = places[shown].get("properties") or {}
            st.markdown(f"#### {table.iloc[shown][title]}")
            if photo and table.iloc[shown][photo]:
                st.markdown(f"![Photo]({table.iloc[shown][photo]})")
            text = layer.describe(properties, fields, None, labels)
            st.markdown(text.replace("\n", "  \n") or "Nothing to show for this place.")
    return title, fields, photo, labels, int((table[fields] == "").any(axis=1).sum()) if fields else 0


def download_layer(places, design):
    st.header("4. Download")
    lost = layer.without_place(places)
    if lost:
        st.warning(f"{len(lost)} of {len(places)} places have no position and will not show on the map: numbers {names_of([str(n) for n in lost])}.")
    if not design:
        st.download_button("Download the layer for uMap", layer.geojson_of(places), "layer_for_umap.geojson", "application/geo+json", type="primary")
        return
    title, fields, photo, labels, incomplete = design
    ways = ["Write the text into each place", "One template for the whole layer"]
    way = st.radio("How should uMap make the pop-up?", ways, index=0 if incomplete else 1, captions=[
        "Leaves empty fields out. Works without any setting in uMap. Later changes in uMap don’t reach the pop-up.",
        "Follows later changes in uMap. Paste the template once. An empty field still shows its label."])
    if incomplete:
        st.write(f"{incomplete} of {len(places)} places have an empty field.")
    if way == ways[0]:
        result = layer.write_descriptions(places, title, fields, photo, labels)
        st.caption("This fills the columns name and description, which uMap shows in its standard pop-up.")
        lost = layer.replaced(places, result)
        if lost:
            st.warning("The map already has other texts there, and this file replaces them: " + ", ".join(f"{column} in {count} place{'' if count == 1 else 's'}" for column, count in lost.items())
                       + ("." if "description" in fields or "description" not in lost else ". To keep your own descriptions, add **description** to the fields above."))
    else:
        result, renamed = layer.rename_unusable(places, [title, *fields, *([photo] if photo else [])])
        new = lambda c: renamed.get(c, c)
        if renamed:
            st.info("uMap can’t use these names in a template, so they changed: " + ", ".join(f"“{a}” is now “{b}”" for a, b in renamed.items()) + ".")
        text = layer.template(new(title), [new(f) for f in fields], new(photo) if photo else None, {new(f): labels.get(f) or f for f in fields})
    st.download_button("Download the layer for uMap", layer.geojson_of(result), "layer_for_umap.geojson", "application/geo+json", type="primary")
    if way == ways[1]:
        st.write("Copy this template:")
        st.code(text, language=None)
    st.markdown("**In uMap**\n\n1. Edit the map and select **Import data**. Choose the file and the layer. To replace the old places, select **Replace layer content**.\n"
                + ("2. Open the settings of the layer, then **Interaction options**. Paste the template into **Popup content template**.\n" if way == ways[1] else "")
                + ("3" if way == ways[1] else "2") + ". Open a few pop-ups, then save the map.")


if active_workspace == "Prepare a map layer":
    st.title("Prepare a layer for uMap")
    st.write("Edit your places as a table, add a list from Excel, and design the pop-up.")
    if open_files():
        current = edit_places()
        add_list(current)
        download_layer(current, design_popup(current))
    st.write(("Your files stay on this device. The app runs inside your browser and sends them nowhere. " if sys.platform == "emscripten" else
              "Your files are processed on a server in the United States and are not saved. In the [browser version](https://adiatmad.github.io/uMap-styler/) they stay on your device. ")
             + "Names, phone numbers and photos become public when you publish the map.")
else:
    st.title({"Review ChatMap reports": "Review ChatMap reports", "Prepare map for uMap": "Approved ChatMap reports"}.get(active_workspace, "How the ChatMap review works"))

# ChatMap review

REVIEW_STATUSES = ("New", "Needs correction", "Verified", "Rejected")
_REVIEW_KEYS = {"_review_id", "_review_status", "_review_notes", "_source_fingerprint", "_source_snapshot", "_reviewed_properties"}


def _canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)

def _fingerprint(value):
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()

def _source_properties(feature):
    return {k: v for k, v in (feature.get("properties") or {}).items() if k not in _REVIEW_KEYS}

def _source_snapshot(feature):
    return {"geometry": feature.get("geometry"), "properties": _source_properties(feature)}

def _review_id(feature, index=0):
    props = _source_properties(feature)
    for key in ("report_id", "message_id", "chatmap_id", "uuid", "id"):
        value = props.get(key)
        if value not in (None, ""):
            return str(value)
    if feature.get("id") not in (None, ""):
        return str(feature["id"])
    # Geometry is a useful stable fallback for repeated exports. If several reports
    # share a location, the importer adds a deterministic suffix rather than dropping one.
    return "cm-" + _fingerprint(_source_snapshot(feature))[:20]

def import_chatmap_geojson(geojson, existing_records=None):
    """Merge a ChatMap GeoJSON export into a saved review progress without overwriting edits."""
    if not isinstance(geojson, dict) or geojson.get("type") != "FeatureCollection":
        raise ValueError("Expected a GeoJSON FeatureCollection.")
    incoming = geojson.get("features")
    if not isinstance(incoming, list):
        raise ValueError("FeatureCollection must contain a features array.")
    existing_records = existing_records or {}
    records = copy.deepcopy(existing_records)
    counts = {"new": 0, "unchanged": 0, "changed": 0, "invalid": 0}
    seen_in_import = set()
    for index, raw in enumerate(incoming):
        if not isinstance(raw, dict) or raw.get("type") != "Feature":
            counts["invalid"] += 1
            continue
        geometry = raw.get("geometry")
        valid_geometry_types = {
            "Point", "MultiPoint", "LineString", "MultiLineString",
            "Polygon", "MultiPolygon", "GeometryCollection"
        }
        if (
            "geometry" not in raw
            or (geometry is not None and (
                not isinstance(geometry, dict)
                or geometry.get("type") not in valid_geometry_types
            ))
            or not isinstance(raw.get("properties", {}) or {}, dict)
        ):
            counts["invalid"] += 1
            continue
        feature = copy.deepcopy(raw)
        props = _source_properties(feature)
        source = {"type": "Feature", "geometry": feature.get("geometry"), "properties": props}
        rid = _review_id(feature, index)
        if rid in seen_in_import:
            rid = rid + "-" + _fingerprint(source)[:8]
        seen_in_import.add(rid)
        fingerprint = _fingerprint(source)
        has_explicit_id = (
            feature.get("id") not in (None, "")
            or any(props.get(key) not in (None, "") for key in ("report_id", "message_id", "chatmap_id", "uuid", "id"))
        )
        if rid not in records and not has_explicit_id:
            # ChatMap exports may omit stable feature IDs. Match an otherwise-unmatched
            # report at the same geometry so changed text/media is flagged as a conflict
            # rather than imported as a second report. Ambiguous shared locations are
            # deliberately not auto-matched.
            geometry_matches = [
                existing_id for existing_id, existing in records.items()
                if existing.get("source", {}).get("geometry") == source.get("geometry")
                and not existing.get("conflict")
            ]
            if source.get("geometry") is not None and len(geometry_matches) == 1:
                rid = geometry_matches[0]
        if rid not in records:
            records[rid] = {
                "id": rid, "source": source, "source_fingerprint": fingerprint,
                "reviewed_properties": copy.deepcopy(props), "status": "New",
                "notes": "", "conflict": False
            }
            counts["new"] += 1
            continue
        current = records[rid]
        if current.get("source_fingerprint") == fingerprint:
            counts["unchanged"] += 1
            continue
        # Incoming changes are staged as a conflict. Never replace a human-reviewed
        # version or silently promote changed content into the publication set.
        current["incoming_source"] = source
        current["incoming_fingerprint"] = fingerprint
        current["conflict"] = True
        if current.get("status") == "Verified":
            current["status"] = "Needs correction"
        counts["changed"] += 1
    return records, counts

def promote_incoming_source(records, rid):
    record = records[rid]
    if not record.get("conflict") or not record.get("incoming_source"):
        return False
    record["source"] = copy.deepcopy(record["incoming_source"])
    record["source_fingerprint"] = record["incoming_fingerprint"]
    record["reviewed_properties"] = copy.deepcopy(record["source"].get("properties") or {})
    record.pop("incoming_source", None)
    record.pop("incoming_fingerprint", None)
    record["conflict"] = False
    record["status"] = "Needs correction"
    return True

def reviewed_geojson(records):
    features = []
    for rid, record in records.items():
        if record.get("status") != "Verified" or record.get("conflict"):
            continue
        source = record.get("source") or {}
        props = copy.deepcopy(record.get("reviewed_properties") or {})
        features.append({
            "type": "Feature",
            "id": str(rid),
            "geometry": copy.deepcopy(source.get("geometry")),
            "properties": props
        })
    return {"type": "FeatureCollection", "features": features}

def working_ledger_geojson(records):
    """Portable backup format: review metadata stays outside publishable properties."""
    return {"type": "ChatMapReviewLedger", "version": 1, "records": records}

def load_working_ledger(data):
    if not isinstance(data, dict) or data.get("type") != "ChatMapReviewLedger" or data.get("version") != 1:
        raise ValueError("Not a supported uMap Styler review-ledger file (version 1).")
    records = data.get("records")
    if not isinstance(records, dict):
        raise ValueError("Saved review progress records must be an object.")
    for rid, record in records.items():
        if not isinstance(record, dict) or record.get("status") not in REVIEW_STATUSES:
            raise ValueError(f"Invalid review record or status for {rid!r}.")
        if not isinstance(record.get("source"), dict) or not isinstance(record.get("reviewed_properties"), dict):
            raise ValueError(f"Invalid source or reviewed properties for {rid!r}.")
    return copy.deepcopy(records)


def normalize_review_text(value):
    """Conservative whitespace-only normalization; preserve spelling and casing."""
    if not isinstance(value, str):
        return value
    return re.sub(r"\s+", " ", value).strip()


def inspect_text_quality(properties):
    """Return possible whitespace issues without mutating the source properties."""
    if not isinstance(properties, dict):
        return []
    findings = []
    for field, value in properties.items():
        if not isinstance(value, str):
            continue
        suggestion = normalize_review_text(value)
        if value != suggestion:
            findings.append({
                "field": str(field),
                "issue": "blank_text" if not suggestion and value else "whitespace",
                "original": value,
                "suggestion": suggestion,
                "severity": "review"
            })
    return findings


def find_text_inconsistencies(records, threshold=0.88):
    """Suggest same-field text variants; similarity is not semantic proof."""
    import difflib
    from collections import Counter, defaultdict

    if not isinstance(threshold, (int, float)) or threshold < 0.5 or threshold > 1:
        raise ValueError("Similarity threshold must be between 0.5 and 1.0.")
    values_by_field = defaultdict(list)
    for record in (records or {}).values():
        properties = record.get("reviewed_properties") or {}
        if record.get("conflict") or record.get("status") == "Rejected" or not isinstance(properties, dict):
            continue
        for field, value in properties.items():
            if isinstance(value, str) and normalize_review_text(value):
                values_by_field[str(field)].append(value)

    findings = []
    for field, values in values_by_field.items():
        counts = Counter(values)
        unique_values = sorted(counts)
        formatting_groups = defaultdict(list)
        for value in unique_values:
            formatting_groups[normalize_review_text(value).casefold()].append(value)
        consumed_pairs = set()
        for group in formatting_groups.values():
            if len(group) < 2:
                continue
            canonical = sorted(group, key=lambda item: (-counts[item], item.casefold(), item))[0]
            findings.append({
                "field": field, "kind": "formatting", "values": group,
                "counts": {item: counts[item] for item in group},
                "canonical": canonical, "similarity": 1.0
            })
            for i, left in enumerate(group):
                for right in group[i + 1:]:
                    consumed_pairs.add(tuple(sorted((left, right))))

        for i, left in enumerate(unique_values):
            left_norm = normalize_review_text(left).casefold()
            if len(left_norm) < 5:
                continue
            for right in unique_values[i + 1:]:
                right_norm = normalize_review_text(right).casefold()
                pair = tuple(sorted((left, right)))
                if pair in consumed_pairs or len(right_norm) < 5:
                    continue
                similarity = difflib.SequenceMatcher(None, left_norm, right_norm).ratio()
                if similarity < threshold:
                    continue
                canonical = sorted((left, right), key=lambda item: (-counts[item], item.casefold(), item))[0]
                findings.append({
                    "field": field, "kind": "possible_typo", "values": [left, right],
                    "counts": {left: counts[left], right: counts[right]},
                    "canonical": canonical, "similarity": round(similarity, 3)
                })
    findings.sort(key=lambda item: (item["field"].casefold(), item["kind"], -item["similarity"], item["values"]))
    return findings


def apply_approved_text_replacements(records, field, replacements):
    """Apply an explicitly approved exact-value mapping to review copies only."""
    if not isinstance(field, str) or not field.strip():
        raise ValueError("A non-empty property field is required.")
    if not isinstance(replacements, dict) or not replacements:
        raise ValueError("Provide at least one approved old-value to new-value mapping.")
    for old, new in replacements.items():
        if not isinstance(old, str) or not isinstance(new, str) or not old or not new.strip():
            raise ValueError("Replacement values must be non-empty text.")
    changed_records = 0
    for record in (records or {}).values():
        if record.get("conflict") or record.get("status") == "Rejected":
            continue
        properties = record.get("reviewed_properties")
        if not isinstance(properties, dict):
            continue
        old_value = properties.get(field)
        if isinstance(old_value, str) and old_value in replacements:
            new_value = replacements[old_value]
            if new_value != old_value:
                properties[field] = new_value
                record["status"] = "Needs correction"
                changed_records += 1
    return changed_records


def apply_approved_whitespace_cleanup(records):
    """Apply only whitespace cleanup after explicit user approval."""
    changed_records = 0
    for record in (records or {}).values():
        if record.get("conflict") or record.get("status") == "Rejected":
            continue
        properties = record.get("reviewed_properties")
        if not isinstance(properties, dict):
            continue
        changed = False
        for field, value in list(properties.items()):
            if isinstance(value, str):
                cleaned = normalize_review_text(value)
                if cleaned != value:
                    properties[field] = cleaned
                    changed = True
        if changed:
            record["status"] = "Needs correction"
            changed_records += 1
    return changed_records

def load_spellcheck_engines():
    """Load local Indonesian Hunspell and bundled English spellcheck engines."""
    from pathlib import Path
    from spylls.hunspell import Dictionary
    from spellchecker import SpellChecker
    dictionary_prefix = Path(__file__).resolve().parent / "dictionaries" / "id_ID"
    if not dictionary_prefix.with_suffix(".dic").is_file() or not dictionary_prefix.with_suffix(".aff").is_file():
        raise FileNotFoundError("Indonesian Hunspell dictionary files are missing.")
    return Dictionary.from_files(str(dictionary_prefix)), SpellChecker(language="en")


def spellcheck_text(value, id_dictionary, english_checker, custom_words=None):
    """Return conservative spelling suggestions without mutating text."""
    if not isinstance(value, str) or not value.strip():
        return []
    safe_words = {str(word).strip().casefold() for word in (custom_words or []) if str(word).strip()}
    token_pattern = re.compile(r"(?<![\w])([^\W\d_][^\W\d_'-]*)(?![\w])", re.UNICODE)
    # URLs, email addresses, and common structured reference IDs are not prose.
    protected_pattern = re.compile(
        r"(?:https?://|www\.)[^\s<>]+"
        r"|\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"
        r"|\b(?:id|uuid|ref|code|ticket|task)[\s:_#-]*[A-Z0-9][A-Z0-9_-]{2,}\b",
        re.IGNORECASE,
    )
    protected_spans = [match.span() for match in protected_pattern.finditer(value)]
    findings = []
    for match in token_pattern.finditer(value):
        if any(start <= match.start(1) and match.end(1) <= end for start, end in protected_spans):
            continue
        token = match.group(1)
        folded = token.casefold()
        if len(token) < 4 or folded in safe_words or token.isupper() or token[0].isupper():
            continue
        try:
            known_id = bool(id_dictionary.lookup(token))
        except Exception:
            known_id = False
        try:
            known_en = bool(english_checker.known([token]))
        except Exception:
            known_en = False
        if known_id or known_en:
            continue
        # Small domain lexicon fallback covers common waste-mapping terms even
        # when a Hunspell suggestion list is empty. This is a suggestion source,
        # never an automatic correction rule.
        candidates = [
            "plastik", "sungai", "sampah", "limbah", "organik", "anorganik",
            "pembuangan", "tumpukan", "bersih", "kotor", "terbuka", "tercemar",
            "plastic", "river", "waste", "dumping", "rubbish", "garbage",
            "collection", "recycling", "community", "location"
        ]
        try:
            candidates.extend(id_dictionary.suggest(token)[:5])
        except Exception:
            pass
        try:
            candidate = english_checker.correction(token)
            if candidate:
                candidates.append(candidate)
        except Exception:
            pass
        unique = []
        for candidate in candidates:
            if isinstance(candidate, str) and candidate.casefold() != folded and candidate.casefold() not in safe_words and candidate.casefold() not in {x.casefold() for x in unique}:
                unique.append(candidate)
        if not unique:
            continue
        import difflib
        ranked = sorted(unique, key=lambda item: difflib.SequenceMatcher(None, folded, item.casefold()).ratio(), reverse=True)
        suggestion = ranked[0]
        similarity = difflib.SequenceMatcher(None, folded, suggestion.casefold()).ratio()
        if similarity < 0.72:
            continue
        findings.append({"token": token, "suggestion_token": suggestion, "similarity": round(similarity, 3), "start": match.start(1), "end": match.end(1)})
    return findings


def spellcheck_properties(properties, id_dictionary, english_checker, custom_words=None):
    """Return field-level suggestions without changing input properties."""
    if not isinstance(properties, dict):
        return []
    findings = []
    for field, value in properties.items():
        if not isinstance(value, str) or not value.strip():
            continue
        tokens = spellcheck_text(value, id_dictionary, english_checker, custom_words)
        if not tokens:
            continue
        corrected = value
        for item in reversed(tokens):
            corrected = corrected[:item["start"]] + item["suggestion_token"] + corrected[item["end"]:]
        findings.append({"field": str(field), "original": value, "suggestion": corrected, "tokens": [item["token"] for item in tokens], "token_suggestions": [item["suggestion_token"] for item in tokens]})
    return findings


def apply_approved_spellcheck_finding(records, rid, field, original, suggestion):
    """Apply one explicit correction to one review copy, never the source."""
    if not isinstance(field, str) or not field.strip():
        raise ValueError("A field name is required.")
    if not isinstance(original, str) or not isinstance(suggestion, str) or not suggestion.strip():
        raise ValueError("Original and non-empty suggestion text are required.")
    record = (records or {}).get(rid)
    if not isinstance(record, dict) or record.get("conflict") or record.get("status") == "Rejected":
        return False
    properties = record.get("reviewed_properties")
    if not isinstance(properties, dict) or properties.get(field) != original or original == suggestion:
        return False
    properties[field] = suggestion
    record["status"] = "Needs correction"
    return True


def merge_project_vocabulary(existing_text, additions):
    """Merge reviewer-approved vocabulary terms without duplicates."""
    existing = [word.strip() for word in re.split(r"[\n,;]+", str(existing_text or "")) if word.strip()]
    seen = {word.casefold() for word in existing}
    for raw_word in additions or []:
        word = str(raw_word).strip()
        if word and word.casefold() not in seen:
            existing.append(word)
            seen.add(word.casefold())
    return "\n".join(existing)


def _add_spellcheck_words_to_vocabulary(words):
    """Update vocabulary widget state in Streamlit's pre-rerun callback."""
    current = st.session_state.get("chatmap_project_vocabulary_editor", "")
    merged = merge_project_vocabulary(current, words)
    st.session_state["chatmap_project_vocabulary_editor"] = merged
    st.session_state["chatmap_project_vocabulary_text"] = merged


def _parse_chatmap_geojson(upload):
    try:
        data = json.loads(upload.getvalue().decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not parse UTF-8 JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise ValueError("ChatMap download must be a GeoJSON FeatureCollection.")
    return data

if active_workspace == "ChatMap guide":
    st.header("Start here")
    st.write("Use this tool to check reports from ChatMap before adding them to your community map. Follow the steps in order. You do not need to understand technical terms.")
    st.subheader("Before you begin")
    st.markdown("""
    - Have the latest report file you downloaded from ChatMap.
    - If you reviewed reports before, find your **saved review progress** file.
    - Make sure you can open and edit the uMap map where these reports belong.
    """)
    st.subheader("Follow these steps")
    render_guide_step(1, "Load your reports", [
        "Choose <strong>Review ChatMap reports</strong> in the menu on the left. If this is your first time, upload the latest file you downloaded from ChatMap and click <strong>Load and check reports</strong>.",
        "If you are returning, first upload your <strong>saved review progress</strong> file, then load the newest report file from ChatMap.",
    ])
    render_guide_step(2, "Check and correct each report", [
        "Choose a report from the list. Read the original information, then update the details in the text box if needed. The box contains formatted text, so keep the punctuation in place. If you are unsure how to change it, leave it unchanged and write a note for the next person. Choose the review result and click <strong>Save this report</strong>.",
        "Do not guess. If you are unsure, add a note and do not approve the report. If a warning says the report has changed, check the new information before approving it.",
    ])
    render_guide_step(3, "Prepare the map file", [
        "Open <strong>Prepare map for uMap</strong>. This page shows how many reports are approved and ready. Download <strong>approved reports for uMap</strong>. Only approved reports without unresolved warnings are included.",
    ])
    render_guide_step(4, "Add the file to uMap", [
        "Open your uMap map and enter edit mode. Choose <strong>Import data</strong>, select the approved reports file you downloaded, check that the points or areas and details look right, then save the map.",
    ])
    render_guide_step(5, "Save your progress for next time", [
        "On <strong>Prepare map for uMap</strong>, download <strong>saved review progress</strong> and keep it somewhere safe. Next time, upload it in <strong>Review ChatMap reports</strong> before loading the newest ChatMap file.",
    ])
    st.warning("This tool does not update uMap by itself. You choose what to approve, import the approved file, check the result, and save the map.")
    st.subheader("What do these words mean?")
    render_term_cards([
        ("Original information", "what came from ChatMap; it is kept so you can compare it with your edits."),
        ("Your edited copy", "the version you can correct."),
        ("Needs checking", "this report is not ready for the map yet."),
        ("Changed since your last check", "a newer ChatMap file has different information; check it again."),
        ("Verified", "you checked the report and approve it for the map."),
        ("Saved review progress", "a backup of your corrections and decisions. It is not the map file."),
    ])

if active_workspace in ("Review ChatMap reports", "Prepare map for uMap"):
    if active_workspace == "Review ChatMap reports":
        st.write("Load reports, check and correct their details, and save your decisions. When finished, open **Prepare map for uMap**.")
    else:
        st.caption("Download only approved reports, then import the file into your uMap map yourself.")
    
    
    if "chatmap_review_records" not in st.session_state:
        st.session_state.chatmap_review_records = {}
    
    if active_workspace == "Review ChatMap reports":
        with st.expander("Step 1: Load saved review progress (only if you have used this tool before)", expanded=not bool(st.session_state.chatmap_review_records)):
            ledger_upload = st.file_uploader("Choose your saved review progress file (optional)", type=["json"], key="chatmap_ledger_upload")
            if ledger_upload and st.button("Load my saved progress", key="restore_chatmap_ledger"):
                try:
                    restored = load_working_ledger(json.loads(ledger_upload.getvalue().decode("utf-8-sig")))
                    st.session_state.chatmap_review_records = restored
                    st.success(f"Restored {len(restored)} review records.")
                except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    st.error(f"Could not load saved progress: {exc}")
        
        with st.expander("Step 2: Load reports from ChatMap", expanded=True):
            chatmap_upload = st.file_uploader("Choose the report file downloaded from ChatMap", type=["geojson", "json"], key="chatmap_geojson_upload")
            if chatmap_upload and st.button("Load and check reports", type="primary", key="import_chatmap"):
                try:
                    parsed = _parse_chatmap_geojson(chatmap_upload)
                    records, counts = import_chatmap_geojson(parsed, st.session_state.chatmap_review_records)
                    st.session_state.chatmap_review_records = records
                    st.success(f"Import checked: {counts['new']} new, {counts['unchanged']} unchanged, {counts['changed']} changed/conflicting, {counts['invalid']} invalid feature(s) skipped.")
                except ValueError as exc:
                    st.error(f"Import failed: {exc}")
        
    records = st.session_state.chatmap_review_records
    if active_workspace == "Review ChatMap reports" and records:
        st.header("Check the reports")
        st.caption("Check each report, resolve change warnings, and save your decision. Only approved reports can move to the map-preparation step.")
        status_counts = {status: sum(1 for r in records.values() if r.get("status") == status) for status in REVIEW_STATUSES}
        status_labels = {
            "New": "Not checked yet",
            "Needs correction": "Needs more checking",
            "Verified": "Approved for map",
            "Rejected": "Do not use",
        }
        metric_cols = st.columns(4)
        for col, status in zip(metric_cols, REVIEW_STATUSES):
            col.metric(status_labels.get(status, status), status_counts[status])
        conflict_count = sum(1 for r in records.values() if r.get("conflict"))
        st.caption(f"{conflict_count} report(s) have newer information that needs checking. These reports cannot be included in the map file until the warning is resolved.")
    
    
        with st.expander("Find text problems and labels that don’t match", expanded=False):
            st.caption("Local checks only: whitespace, case/format variants, and similar values within the same field. Similarity is a clue, not proof. No report text is sent to an external service.")
            if st.button("Scan reviewed text", key="chatmap_text_quality_scan"):
                issue_rows = []
                for rid, rec in records.items():
                    for issue in inspect_text_quality(rec.get("reviewed_properties") or {}):
                        issue_rows.append({
                            "Report ID": rid, "Field": issue["field"], "Issue": issue["issue"],
                            "Original": issue["original"], "Suggestion": issue["suggestion"]
                        })
                st.session_state.chatmap_text_quality_issues = issue_rows
                st.session_state.chatmap_text_quality_findings = find_text_inconsistencies(records)

            st.markdown("**Indonesian + English spelling suggestions**")
            st.caption("Local dictionary checks only. Capitalized words, acronyms, and project-vocabulary terms are skipped conservatively. Nothing changes until you approve a suggestion.")
            vocabulary_text = st.text_area(
                "Project vocabulary (one word per line)",
                value=st.session_state.get("chatmap_project_vocabulary_text", "Kaliwlingi\nBrebes\nChatMap\nuMap\nWhatsApp\nMangrovesari"),
                height=100, key="chatmap_project_vocabulary_editor",
                help="Add place names, local terms, abbreviations, and valid regional words to reduce false positives."
            )
            st.session_state.chatmap_project_vocabulary_text = vocabulary_text
            custom_words = [word.strip() for word in re.split(r"[\n,;]+", vocabulary_text) if word.strip()]
            scan_spelling = st.button("Scan Indonesian + English spelling", key="chatmap_spellcheck_scan", type="primary")
            clear_spelling = st.button("Clear spelling results", key="chatmap_spellcheck_clear")
            if clear_spelling:
                st.session_state.pop("chatmap_spellcheck_findings", None)
                st.rerun()
            if scan_spelling:
                try:
                    if "chatmap_spellcheck_engines" not in st.session_state:
                        st.session_state.chatmap_spellcheck_engines = load_spellcheck_engines()
                    id_dictionary, english_checker = st.session_state.chatmap_spellcheck_engines
                    spell_rows = []
                    for rid, rec in records.items():
                        if rec.get("conflict") or rec.get("status") == "Rejected":
                            continue
                        for finding in spellcheck_properties(rec.get("reviewed_properties") or {}, id_dictionary, english_checker, custom_words):
                            spell_rows.append({"report_id": rid, **finding})
                    st.session_state.chatmap_spellcheck_findings = spell_rows
                    st.success(f"Spelling scan complete: {len(spell_rows)} field(s) need human review. No data was changed.")
                except Exception as exc:
                    st.error(f"Local spelling engine could not start: {exc}")
            if "chatmap_spellcheck_findings" in st.session_state:
                spell_rows = st.session_state.chatmap_spellcheck_findings
                if not spell_rows:
                    st.success("No spelling suggestions found. This does not guarantee spelling or grammar is correct.")
                else:
                    st.write(f"**Spelling suggestions awaiting review: {len(spell_rows)}**")
                    for row_index, row in enumerate(spell_rows):
                        rid = row["report_id"]
                        with st.container(border=True):
                            st.markdown(f"**Report:** {rid} · **Field:** {row['field']}")
                            st.write("Original")
                            st.code(row["original"], language=None)
                            st.write("Suggested")
                            st.code(row["suggestion"], language=None)
                            st.caption("Possible tokens: " + ", ".join(row["tokens"]))
                            if st.button("Approve this correction", key=f"approve_spell_{row_index}_{_fingerprint([rid, row['field'], row['original']])[:8]}"):
                                applied = apply_approved_spellcheck_finding(records, rid, row["field"], row["original"], row["suggestion"])
                                if applied:
                                    st.session_state.chatmap_review_records = records
                                    st.session_state.chatmap_spellcheck_findings = [item for item in spell_rows if not (item["report_id"] == rid and item["field"] == row["field"] and item["original"] == row["original"])]
                                    st.success("Correction applied to this review copy only. The record is now Needs correction.")
                                    st.rerun()
                                else:
                                    st.warning("Not applied: record changed, conflicted/rejected, or no longer eligible. Scan again.")
                            st.button(
                                "Add flagged words to vocabulary",
                                key=f"vocab_spell_{row_index}_{_fingerprint([rid, row['field'], row['original']])[:8]}",
                                on_click=_add_spellcheck_words_to_vocabulary,
                                args=(row["tokens"],),
                                help="Adds the flagged tokens to the editable vocabulary above."
                            )

            if "chatmap_text_quality_issues" in st.session_state:
                issue_rows = st.session_state.chatmap_text_quality_issues
                if issue_rows:
                    st.write(f"**Whitespace findings:** {len(issue_rows)}")
                    st.dataframe(pd.DataFrame(issue_rows), width="stretch")
                    st.warning("Whitespace cleanup is proposed, not applied automatically.")
                    if st.button("Approve and apply whitespace-only cleanup", key="approve_whitespace_cleanup"):
                        changed = apply_approved_whitespace_cleanup(records)
                        st.session_state.chatmap_review_records = records
                        st.success(f"Applied whitespace cleanup to {changed} eligible record(s). Changed records are now Needs correction and must be reviewed again.")
                        st.rerun()
                else:
                    st.success("No whitespace issues found in reviewed text.")
            if "chatmap_text_quality_findings" in st.session_state:
                findings = st.session_state.chatmap_text_quality_findings
                if findings:
                    st.write(f"**Potential inconsistent labels / typos:** {len(findings)}")
                    options = list(range(len(findings)))
                    selected_finding = st.selectbox(
                        "Choose a suggested cluster",
                        options=options,
                        format_func=lambda idx: (
                            f"{findings[idx]['field']}: {' ↔ '.join(findings[idx]['values'])} "
                            f"({findings[idx]['kind']}, similarity {findings[idx]['similarity']:.3f})"
                        ),
                        key="chatmap_text_cluster_choice"
                    )
                    finding = findings[selected_finding]
                    st.write("Values and counts in this cluster:")
                    st.dataframe(pd.DataFrame([
                        {"Value": value, "Count": finding["counts"].get(value, 0)}
                        for value in finding["values"]
                    ]), width="stretch")
                    st.caption("Review the context before merging. Similar spelling can represent different places, objects, or meanings.")
                    approved_value = st.text_input(
                        "Approved canonical value (editable)",
                        value=finding["canonical"],
                        key=f"chatmap_canonical_{selected_finding}"
                    )
                    if st.button("Approve this mapping across eligible records", key="apply_text_cluster"):
                        if not approved_value.strip():
                            st.error("Canonical value cannot be empty.")
                        else:
                            mapping = {value: approved_value for value in finding["values"] if value != approved_value}
                            try:
                                changed = apply_approved_text_replacements(records, finding["field"], mapping)
                                st.session_state.chatmap_review_records = records
                                st.success(f"Applied the approved mapping to {changed} eligible record(s). Changed records are now Needs correction and must be reviewed again.")
                                st.rerun()
                            except ValueError as exc:
                                st.error(f"Mapping not applied: {exc}")
                else:
                    st.success("No likely same-field text variants found at the current similarity threshold.")
            else:
                st.info("Run the scan to inspect whitespace issues and likely text variants.")
    
        with st.expander("Review and correct one report", expanded=True):
            ids = list(records.keys())
            status_labels = {"New": "Not checked yet", "Needs correction": "Needs more checking", "Verified": "Approved for map", "Rejected": "Do not use"}
            labels = {rid: f"{rid}: {status_labels.get(records[rid].get('status', 'New'), records[rid].get('status', 'New'))}" + (" (needs another check)" if records[rid].get("conflict") else "") for rid in ids}
            selected_id = st.selectbox("Report", options=ids, format_func=lambda rid: labels[rid], key="selected_chatmap_report")
            record = records[selected_id]
            st.write("**Original information from ChatMap (kept unchanged)**")
            st.json(record.get("source", {}))
            if record.get("conflict"):
                st.warning("A newer ChatMap file contains different information for this report. Your earlier edits are safe. Check the new information before approving it.")
                st.json(record.get("incoming_source", {}))
                if st.button("Use the updated information and check this report again", key="accept_chatmap_incoming"):
                    promote_incoming_source(records, selected_id)
                    st.session_state.chatmap_review_records = records
                    st.rerun()
            properties_text = st.text_area(
                "Your corrected report details",
                value=json.dumps(record.get("reviewed_properties") or {}, ensure_ascii=False, indent=2),
                height=220,
                key=f"review_props_{selected_id}",
                help="This box shows the report details as structured text. Change only the information you need and keep the punctuation around it. If you are unsure, leave it unchanged and write a note below."
            )
            status_labels = {"New": "Not checked yet", "Needs correction": "Needs more checking, not ready for the map", "Verified": "Approved for the map, I checked it", "Rejected": "Do not use on the map"}
            status = st.selectbox("What is the review result?", options=REVIEW_STATUSES, format_func=lambda value: status_labels.get(value, value), index=REVIEW_STATUSES.index(record.get("status", "New")), key=f"review_status_{selected_id}")
            notes = st.text_area("Notes for the next person (optional)", value=record.get("notes", ""), key=f"review_notes_{selected_id}")
            if st.button("Save this report", type="primary", key="save_chatmap_review"):
                try:
                    corrected = json.loads(properties_text)
                    if not isinstance(corrected, dict):
                        raise ValueError("The report details are not in the expected format. Undo the last change or restore the punctuation, then try again.")
                    if status == "Verified" and record.get("conflict"):
                        raise ValueError("Resolve the incoming-source conflict before marking this record Verified.")
                    record["reviewed_properties"] = corrected
                    record["status"] = status
                    record["notes"] = notes
                    st.session_state.chatmap_review_records = records
                    st.success("Your changes are saved for this session. On **Prepare your map**, download **saved review progress** so you can continue another time.")
                except json.JSONDecodeError:
                    st.error("Could not save because the report details are not in the expected format. Undo the last change or restore the punctuation, then try again.")
                except ValueError as exc:
                    st.error(f"Could not save this report: {exc}")

if active_workspace == "Prepare map for uMap":
    st.header("Prepare your map")
    st.write("Use this page to make a file of approved reports for your uMap map. Nothing is sent to uMap automatically.")
    if not records:
        st.info("**No reports loaded yet.** First open **Review ChatMap reports**, load your ChatMap report file, and check the reports. Then return here.")
    else:
        publishable = reviewed_geojson(records)
        ready_count = len(publishable["features"])
        st.subheader("Step 1: Check what is ready")
        st.write(f"**Reports ready for your map: {ready_count} of {len(records)}**")
        if ready_count:
            st.dataframe(pd.DataFrame([
                {"Report": rid, "Review result": {"New": "Not checked yet", "Needs correction": "Needs more checking", "Verified": "Approved for map", "Rejected": "Do not use"}.get(rec.get("status"), rec.get("status")), "Needs another check": "Yes" if rec.get("conflict") else "No", "Notes": rec.get("notes", "")}
                for rid, rec in records.items()
            ]), width="stretch")
            st.caption("Only reports marked **Verified** with no unresolved change warning are included.")
            with st.expander("Preview the approved reports"):
                st.json(publishable)
        else:
            st.warning("No reports are ready yet. Return to **Review ChatMap reports**, check each report, choose **Verified**, and save it. Resolve any change warnings first.")
        st.subheader("Step 2: Download reports for uMap")
        st.write("Save the approved reports file to your computer. You will add this file to uMap yourself.")
        st.download_button(
            "Download approved reports for uMap",
            data=json.dumps(publishable, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="verified_for_umap.geojson",
            mime="application/geo+json",
            disabled=not bool(publishable["features"]),
            key="download_verified_chatmap_geojson"
        )
        st.subheader("Step 3: Save your progress for next time")
        st.write("Keep this backup safe. It remembers your corrections and review decisions. It is not the file you import into your map.")
        st.download_button(
            "Download saved review progress",
            data=json.dumps(working_ledger_geojson(records), ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="chatmap_review_progress.json",
            mime="application/json",
            key="download_chatmap_review_ledger"
        )
        st.subheader("Step 4: Add the approved file to uMap")
        st.markdown("""
        1. Open your uMap map and enter edit mode.
        2. Choose **Import data** and select the file named verified_for_umap.geojson.
        3. Check that the points or areas appear in the right places and their details look correct.
        4. Save your uMap map.
        
        If you cannot find **Import data**, make sure you are editing the map. The button position can vary.
        """)
        st.warning("Downloading does not update uMap. Check the map before saving. Reports that are not approved are not included.")
