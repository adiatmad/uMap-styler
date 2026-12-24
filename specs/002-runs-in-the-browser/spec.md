# Specification: the app runs inside the browser

**Created**: 2026-12-23
**Status**: Waiting for the owner. Merging it means he agrees.

## Why

Map files can have phone numbers and names. On Streamlit they go to a server in the United States. The app also sleeps after 12 hours without visitors, and with one user it is nearly always asleep.

## Options

| Option | Verdict |
|---|---|
| Stay on Streamlit only | Works, but files go to a server in the United States and the app sleeps after 12 hours |
| Another server (Hugging Face, Render and others) | Moves the same problem to another server |
| Write it again in JavaScript | Smallest download, but every check must be built and tested a second time |
| **Same Python code inside the browser, on GitHub Pages** | **Chosen.** Files stay on the device, nothing sleeps, no code is written twice |

## Requirements

- **FR-001** The file that a person opens MUST NOT leave the device. The page MUST tell the browser to block connections to other sites.
- **FR-002** Both versions MUST run the same code and give the same result.
- **FR-003** While loading, the page MUST say how much it downloads. If loading fails, it MUST say so and offer the Streamlit version.
- **FR-004** The versions of all downloaded parts MUST be fixed, so that a change elsewhere can't break the app.
- **FR-005** It MUST need no build step. Changing a .py file on GitHub is enough.

## The price

- The first visit downloads about 40 MB. That is slow on a weak connection.
- Old phones with little memory may fail. We did not test one.
- The app depends on stlite, a project kept mostly by one developer. The Streamlit version stays as a way back.

## Plan

One new file, `index.html`, loads stlite 1.14.0 from jsDelivr and the .py files from this repository. GitHub Pages serves the main branch.

- [x] Run the app inside a browser, from upload to download
- [x] Block connections to other sites, and test that with a request
- [x] Loading and error messages
- [x] Test that `index.html` lists every file
- [x] README
- [ ] Turn on GitHub Pages (after the merge)
- [ ] Open the live page on a real phone, on a slow connection
