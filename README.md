# AI Background Remover

![Background Remover](docs/cover.jpg)


A production-ready Flask + rembg (U²-Net) web app for removing image backgrounds. Upload
one or many images, preview before/after, and download transparent PNGs (or ZIP for
batches).

## Screenshots

**Upload one or many images**

![Upload one or many images](docs/screenshots/upload.jpg)

**Background removed**

![Background removed](docs/screenshots/result.jpg)

## Stack

Python 3.12+, Flask, rembg / onnxruntime, Pillow, vanilla HTML/CSS/ES6 + Bootstrap 5.

## Features

- Drag & drop + browse upload, single or batch (up to 15 files, 15MB each)
- Formats in: PNG, JPG, JPEG, WEBP, BMP, TIFF, GIF (first frame)
- AI background removal via rembg (U²-Net)
- Output options: transparent, white, custom color, or blurred background
- Before/after preview per image, single PNG download or ZIP for batches
- Content-sniffing validation (rejects disguised/corrupted files, not just by extension)
- UUID filenames (no overwrite, no path traversal), auto-cleanup of temp files by TTL
- Rate limiting, security headers, structured logging (no `print()`)

## Local development

```bash
python -m venv venv
source venv/Scripts/activate   # Windows Git Bash; venv\Scripts\activate.bat on cmd
pip install -r requirements.txt
cp .env.example .env            # adjust SECRET_KEY etc.
python app.py                   # http://127.0.0.1:5000
```

> First request that removes a background will download the U²-Net model (~176MB) to
> `~/.u2net/` — this only happens once.

## Configuration

All configuration lives in `config.py`, sourced from environment variables (see
`.env.example`):

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Flask signing key — set a real random value in production |
| `MAX_CONTENT_LENGTH_MB` / `MAX_FILES_PER_BATCH` | Upload limits |
| `FILE_TTL_MINUTES` / `CLEANUP_INTERVAL_MINUTES` | How long temp files live before the background cleanup job purges them |
| `REMBG_MODEL` | `u2net` (best quality, default), `u2netp` (smaller/faster), `isnet-general-use` (sharper edges) |
| `CORS_ALLOWED_ORIGINS` | Comma-separated origins allowed to call `/api/*` cross-origin |
| `TRUST_PROXY` | Set `True` when behind nginx/Apache so `X-Forwarded-*` headers are honored |

## Production deployment

### Gunicorn (Render / Railway / VPS)

```bash
gunicorn -w 1 --threads 4 -b 0.0.0.0:8000 app:app
```

**Known constraint:** job metadata is tracked in in-process memory (`app.py: JOBS`), not
a shared store. Keep `-w 1` (single worker) — scaling to multiple worker processes will
cause `/api/preview` and `/api/download` to intermittently 404 depending on which worker
handled `/api/upload`. Scale concurrency via `--threads` instead, or move `JOBS` to
Redis/SQLite before running multiple workers or replicas.

### Render / Railway

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn -w 1 --threads 4 -b 0.0.0.0:$PORT app:app`
- Set env vars from `.env.example` in the dashboard.

### Ubuntu VPS / DigitalOcean

```bash
sudo apt install python3.12-venv nginx
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
gunicorn -w 1 --threads 4 -b 127.0.0.1:8000 app:app
```

Put nginx in front with `client_max_body_size` matching `MAX_CONTENT_LENGTH_MB`, and
proxy to `127.0.0.1:8000`.

### Embedding on fastclippingpath.com

- Set `TRUST_PROXY=True` behind a reverse proxy.
- If called cross-origin via `fetch()`, set `CORS_ALLOWED_ORIGINS` to the parent site.
- The CSP's `frame-ancestors` (`app.py`) already allows framing from
  `fastclippingpath.com` — update it if the embedding domain changes.

## Project structure

```
app.py              Flask app + routes (/api/upload, /api/remove-bg, /api/download, /api/download-zip)
config.py           Environment-driven configuration
utils/background.py rembg session + white/color/blur post-processing
utils/helpers.py    Validation, secure filenames, cleanup
utils/exceptions.py Typed errors mapped to JSON responses
utils/logger.py     Rotating file + console logging
templates/index.html Single-page UI
static/css/style.css Custom styles on top of Bootstrap 5
static/js/app.js    Drag-drop, upload, processing, preview, downloads
uploads/ processed/ logs/  Runtime storage (gitignored, auto-purged)
```

## Security

- MIME/content validation via Pillow (`Image.verify()`), not just file extension
- `MAX_CONTENT_LENGTH` enforced at the Flask/Werkzeug layer (rejects oversized bodies
  before they're fully buffered)
- UUID-based filenames — client-supplied names are never used on disk
- Rate limiting on upload/process/zip endpoints
- Security headers: CSP, `X-Content-Type-Options`, `Referrer-Policy`
- No `eval`/`exec`/shell calls on user input; no executable extensions accepted
