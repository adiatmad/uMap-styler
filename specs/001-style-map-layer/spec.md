# Specification: style a map layer for uMap

**Created**: 2026-12-23
**Status**: Agreed. The owner answered questions first and left the details open.

## Why

The owner made this tool for the evacuation maps in Karangasem, Bali. He used it to edit map data as a table, join and combine files, and style the pop-ups. Later the app grew a workflow for reviewing ChatMap reports, and the part used in Bali moved under "Advanced tools", in five steps with mixed Indonesian and English text.

We used that part again with a file like the ones from Bali:

| Problem | Effect |
|---|---|
| Colors and icons (`_umap_options`) came back as broken text | uMap ignores them. Every pin loses its style |
| Numbers and yes/no values came back as text, "N/A" and empty values disappeared | Sorting and rules in uMap stop working |
| A name that appears twice in the added file doubled the place | One assembly point became two on the map |
| Places without a match in the added file were not reported | Missing data went unnoticed |
| Some words changed without asking: "jalur" was deleted, "help" became "helip" | Wrong text in an evacuation map |
| Each pop-up was 1 KB of HTML in every place | A changed number needs the whole styling again |

## User stories

1. **Edit a layer (P1).** A map maker opens one or more files, changes values in the table, and downloads a file for uMap. Everything they didn't touch is the same as before.
2. **Join a table (P1).** They add an Excel or CSV list, choose the column that both files share, and see how many places matched and which did not.
3. **Design the pop-up (P1).** They choose a title, fields, labels and a photo, see the pop-up of a real place, and paste one short template into uMap.
4. **Review ChatMap reports (P2).** Works as before.

## Requirements

- **FR-001** Values that nobody changed MUST come out exactly as they came in, with their type, style and position.
- **FR-002** The app MUST NOT change words by itself.
- **FR-003** A join MUST NOT add or remove places. It MUST report places without a match, and names that appear twice in the added file.
- **FR-004** A join MUST NOT replace a value that is already there, unless the person asks for it.
- **FR-005** People MUST be able to edit in the browser or in Excel, and bring the Excel file back.
- **FR-006** The pop-up MUST use uMap's own text format. The app MUST offer one template for the layer, and as a second choice a text in each place that leaves empty fields out.
- **FR-007** Column names that uMap can't use in a template MUST be renamed, and the person MUST see it.
- **FR-008** Places without a position MUST be counted before the download.
- **FR-009** Text such as "Nama: Pura | Kapasitas: 200" MUST be splittable into columns.
- **FR-010** The interface is in plain English.
- **FR-011** A full backup from uMap has all layers (the Tulamben map has 14). The person MUST choose one, so that layers never get mixed.

## Success

- The test layer goes in and out without any difference.
- The template and the text in each place work in HOT uMap. Tested on 2026-12-23 in a new map that was not saved.

## Not included

Colors by value (uMap has rules for that), a map preview, and writing to uMap directly.

## Plan

Python and Streamlit as before. One new package, `openpyxl`: the app offered Excel files but never installed what it needs to read them. `layer.py` has the functions without any screen, so tests can import it. `app.py` keeps the screens. The old steps 0 and A to D and their functions go away.

- [x] Tests for a round trip, edits, joins, templates
- [x] `layer.py`
- [x] New first screen, ChatMap screens second
- [x] Test the template in HOT uMap
- [x] README
- [ ] Use it with a full backup of a real map from Bali (the owner)
