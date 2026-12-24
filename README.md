# uMap Styler

Prepare a layer for [uMap](https://umap.hotosm.org/): edit the places as a table, add a list from Excel, and design the pop-up. It also has a review for reports from [ChatMap](https://chatmap.hotosm.org/).

[Open the app](https://adiatmad.github.io/uMap-styler/)

## Where it was used

I made it for the evacuation maps in Karangasem, Bali. You can open them: [Tulamben](https://umap.hotosm.org/en/map/route-evacuation-in-tulamben-village-karangasem-ba_1382) and [Amerta Bhuana](https://umap.hotosm.org/en/map/route-evacuation-in-amerta-bhuana-village-karangas_1871). I used it to edit the map data, combine files and style the pop-ups. BPBD Karangasem and the villages collected the data. Nobody else has used the app on a real map yet, as far as I know.

The version from December 2026 is a rebuild of that part. It was tested with made-up places, also in HOT uMap.

## Prepare a map layer

1. In uMap, open **Share and download** and select **full backup**. The file has all layers of the map.
2. Choose the file in the app, and then one layer. GeoJSON works too, and so do CSV and Excel files with a latitude and a longitude column.
3. Edit the table in the browser, or download it for Excel and bring it back.
4. Add a list if you have one. The app says which places it found, which are missing, and which names appear twice.
5. Choose the title, fields, labels and photo of the pop-up. You see the pop-up of a real place.
6. Download the file and import it into uMap. The app shows the steps.

What you don't change stays as it was, also after a trip through Excel: texts, colors, icons, numbers and positions. The app doesn't correct words by itself.

The pop-up text goes into the columns `name` and `description`. If your places already have other texts there, the app warns you and says how many it would replace.

There are two kinds of pop-up:

| | Text in each place | One template for the layer |
|---|---|---|
| Setting in uMap | None | Paste the template once |
| Empty fields | Left out | The label still shows |
| You change a value in uMap later | The pop-up keeps the old text | The pop-up follows |

## Run it on your own computer

Most people don't need this. For your own copy you need Python 3.11 or newer.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Tests: `python -m unittest discover -s tests`

`index.html` is the browser version for GitHub Pages. It lists the files that the app needs, so add new files there. `layer.py` has the functions for tables, lists and pop-ups. `app.py` has the screens and the ChatMap review. The [spec](specs/001-style-map-layer/spec.md) says what the app must do.

## Your data

| | [Browser version](https://adiatmad.github.io/uMap-styler/) | [Streamlit version](https://umap-styler.streamlit.app/) |
|---|---|---|
| Where your file goes | Nowhere. It stays on your device | To a server in the United States |
| First visit | Downloads about 40 MB | Downloads less |
| After 12 hours without visitors | Always there | Asleep. Select the button and wait a minute or two |
| Best for | Normal use, and files with names or phone numbers | A slow connection or an old phone |

Both run the same code. The browser version uses [stlite](https://github.com/whitphx/stlite), which runs Python and Streamlit inside the browser.

Neither version saves your files. Names, phone numbers and photos become public when you publish the map, so check that people agreed.

## ChatMap review

1. **Review ChatMap reports**: load the newest ChatMap file, check the reports and save corrections.
2. **Prepare map for uMap**: download only the approved reports, then import them into uMap yourself.
3. **ChatMap guide**: the same steps in more detail.

Download the **saved review progress** after changes and keep it with the project. Upload it next time to continue.

### Text-quality and consistency review

The ChatMap review panel includes a local text-quality scan for whitespace issues and same-field value variants. It can suggest likely spelling variants by comparing strings already present in the imported records; similarity is a clue, not proof that two labels mean the same thing. This is designed for mixed Indonesian/English text and avoids sending reports to an external language service.

- Scanning is read-only and does not change source properties.
- Whitespace cleanup changes only the review copy after you explicitly approve it.
- Cluster replacements require an explicit canonical value and button click. Only exact matching values in non-conflicted, non-rejected review records are changed.
- Changed records are demoted to `Needs correction`, including previously verified records, so they must be reviewed again.
- Original source properties remain unchanged. No suggestion is auto-applied or auto-published.

### Safety and synchronization limits

- Only records marked `Verified` and without an unresolved source conflict are included in the publishable GeoJSON.
- Changed records are flagged for re-review instead of silently replacing corrected data. Where a ChatMap feature has no stable ID, the importer uses an unambiguous matching geometry as a fallback; reports at shared locations can be ambiguous and must be checked by a human.
- The review ledger is the working record. The verified-only GeoJSON is a publication snapshot, not an automatic sync.
- **This version does not write directly to HOT uMap.** Import the verified-only GeoJSON through the map editor of [HOT uMap](https://umap.hotosm.org/) and check the result before you share it. Do not upload the review ledger to uMap.
- ChatMap exports can include personal names, messages, coordinates, and media links. Check consent, data minimization, and public visibility before publishing.

### Local Indonesian-English spelling review

The ChatMap text-quality panel can run a local, suggestion-only spelling scan using the bundled Indonesian Hunspell dictionary and the English dictionary provided by pyspellchecker. It does not send report text to an external service. Capitalized tokens are skipped conservatively to reduce false positives for names and places; add local/regional terms, acronyms, and project vocabulary to the vocabulary list. Vocabulary is kept in the current app session, so save a copy for reuse.

- Every suggestion shows original and proposed text; nothing is auto-corrected.
- Approving a suggestion edits only that one record's reviewed copy and moves it to Needs correction.
- Source properties and geometry are preserved; conflicted and rejected records are not eligible.
- A missing suggestion does not mean the text is correct. Grammar, context, and many proper nouns require human review.

The Indonesian Hunspell files in `dictionaries/` are from shuLhan/hunspell-id (https://github.com/shuLhan/hunspell-id), distributed under LGPL-3.0-or-later; the upstream license text is included alongside the dictionary. The English dictionary is provided by pyspellchecker. See the upstream projects for license and attribution details.

## License

See [LICENSE](LICENSE). The dictionary files have their own license, see above.

## AI-assisted development

I made this with AI help for the design, the code and the texts. I check and approve what goes in.
