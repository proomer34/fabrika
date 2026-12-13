# Fabrika
Fabrika is a local-first studio for planning and producing AI-assisted video. The Python backend and browser interface organize scripts, scenes, references, draft clips, transformations, and final exports in one workspace.

This is an initial public release of an existing project. Generated clips, sample media whose redistribution rights have not been verified, local data, and credentials are intentionally not included. Hosted providers are optional by workflow, may require a separate account, and may bill for generation. No API credentials are included.

## Run locally
Requires Python 3.11+ and FFmpeg for media operations.
```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn sunucu:app --host 127.0.0.1 --port 8800
```
Open http://127.0.0.1:8800. Configure only the providers you intend to use with your own local environment; see .env.example. Never commit credentials. Keep this development server bound to localhost.

See [usage notes](KULLANIM.md) (Turkish), [third-party notices](UCUNCU_TARAF.md), and [license](LICENSE).

For an offline demonstration, start with FABRIKA_SAHTE=1 (mock generation). The bundled Three.js viewer components are covered by THREE-LICENSE.txt.
