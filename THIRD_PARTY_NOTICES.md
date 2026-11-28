# Third-Party Notices

## Scholarime-derived code

`examsaver/scholar_tools/symbolic_derive.py` and
`examsaver/scholar_tools/scholarly_chart.py` are derived from Scholarime and
relicensed by their copyright holder for this AGPL-3.0 project. See
`examsaver/scholar_tools/PROVENANCE.md`.

The original Scholarime repository as a whole and its third-party components are
not bundled here; only the two relicensed modules above are included. The
non-commercial Scholarime modules (screening and less-ai-tone material) and
their third-party dependencies are excluded.

## Runtime dependencies

The project depends on, but does not vendor, the following packages:

- FastAPI / Uvicorn / Pydantic — MIT / BSD-family licenses
- httpx — BSD-3-Clause
- Pillow — HPND
- SymPy — BSD-3-Clause
- keyring — MIT
- cryptography — Apache-2.0 / BSD-3-Clause
- React, Vite, KaTeX, react-markdown and related frontend packages — MIT/BSD-family licenses
- html2canvas — MIT
- jsPDF — MIT
- pypdf — BSD-3-Clause
- python-multipart — Apache-2.0
- fsrs — MIT
- RDKit — BSD-3-Clause
- pytesseract — Apache-2.0
- Ollama / SearXNG — external services, not bundled

Image results fetched at runtime are not part of this source distribution. Their
source, author and license are shown in the image cards; the original source
page is the authoritative license reference.

## Packaged desktop builds

The optional Windows, macOS, and Linux bundles additionally include:

- Python runtime — PSF License
- Tcl/Tk runtime used by the desktop control window — BSD-style Tcl/Tk license
- PyInstaller bootloader — GPL-2.0-or-later with the PyInstaller exception

Build tooling (PyInstaller, Inno Setup, appimagetool, GitHub Actions runners) is
not part of the application source. Users can run the packaged executable with
command-line flags to skip the desktop control window.
