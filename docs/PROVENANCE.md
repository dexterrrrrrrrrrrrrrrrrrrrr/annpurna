# Reference inspection and provenance

Inspected December 9, 2026 via the connected GitHub service:

- Repository: https://github.com/Zeeshan-X11/Ann-Seva
- Default branch: main
- Inspected commit: a3200deee7999785e17f686ef8008af08ef615ec
- Metadata: https://api.github.com/repos/Zeeshan-X11/Ann-Seva
- Complete recursive tree: https://api.github.com/repos/Zeeshan-X11/Ann-Seva/git/trees/a3200deee7999785e17f686ef8008af08ef615ec?recursive=1
- Inspected source: README.md, apps/api/src/models.ts, apps/api/src/app.ts, apps/web/src/App.tsx.

The reference is a TypeScript npm-workspace monorepo with React/Vite web UI, Express API, Mongoose/MongoDB replica-set transactions, shared role/lifecycle types, upload processing and authentication. Its working baseline includes four roles, verification, donor batch submission, human review, NGO allocation, driver assignment/pickup/delivery, NGO received-quantity confirmation, notifications and audit events. Its optimizer and vision services are reserved directories containing README stubs.

At inspection GitHub metadata reported `license: null`; the full recursive tree contained no LICENSE or equivalent license file. Public visibility was not treated as a grant to redistribute source. This project preserves useful domain workflows through new source authored for this task. It does not copy upstream code, CSS, illustrations or assets and does not modify the upstream repository.

The implementation intentionally changes the runtime architecture to Flask/SQLite and a browser client without a build step, so the software-only MVP runs on an ordinary laptop without a MongoDB replica set, Docker or hardware. Added working capabilities are transparent declared-detail screening, NGO demands with transactional reservations, explainable matching, OR-Tools route feasibility/planning, voluntary position sharing, QR trace pages and receipt-based analytics.

No open-source license for this new private project has been selected on the owner's behalf. Dependency licenses remain with their respective packages; Flask/Werkzeug/Jinja use BSD-family licenses, OR-Tools uses Apache-2.0 and python-qrcode uses BSD. Installed dependency distributions carry their authoritative license texts. Do not infer a license for the reference from this project.

The subsequent vision upgrade adds original image validation, a SQLite inference queue, real Ollama/Gemma 3 multimodal calls and private photo review. No vision source or model weights were copied from the upstream reference. Pillow carries its own dependency license; Gemma model terms apply separately to the optional model download.

The hosted upgrade adds an original NVIDIA NIM REST adapter for Nemotron 3 Nano Omni. No model weights or NVIDIA API key are distributed. NVIDIA model/API terms apply separately. Leaflet 1.9.4 is vendored unmodified from its published npm distribution; its BSD-2-Clause license is included at `annapurna/static/vendor/leaflet/LICENSE`. OpenStreetMap-derived responses/tiles are attributed to contributors under ODbL; no map tiles are bundled.
