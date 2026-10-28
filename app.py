"""AI Background Remover - Flask application."""
from __future__ import annotations

import io
import os
import time
import uuid
import zipfile
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask, jsonify, render_template, request, send_file
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config, get_config
from utils.background import (
    apply_blur_background,
    apply_color_background,
    apply_white_background,
    compress_png,
    remove_background,
)
from utils.exceptions import AppError, JobNotFoundError, ValidationError
from utils.helpers import (
    cleanup_old_files,
    generate_secure_filename,
    validate_batch_size,
    validate_file_size,
    validate_image,
)
from utils.logger import configure_logging, get_logger

limiter = Limiter(key_func=get_remote_address, default_limits=[])
_scheduler: BackgroundScheduler | None = None

# In-memory job registry: job_id -> metadata. Single-process only (see README
# "Known constraints") -- move to Redis/SQLite before scaling to multiple workers.
JOBS: dict[str, dict] = {}


def create_app() -> Flask:
    config = get_config()
    config.ensure_storage_dirs()
    configure_logging(config.LOG_FOLDER, config.LOG_LEVEL)
    logger = get_logger(__name__)

    app = Flask(__name__)
    app.config.from_object(config)

    if config.TRUST_PROXY:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    limiter.init_app(app)
    if config.CORS_ALLOWED_ORIGINS:
        CORS(app, resources={r"/api/*": {"origins": config.CORS_ALLOWED_ORIGINS}})

    _register_routes(app, config, logger)
    _register_error_handlers(app)
    _register_security_headers(app)

    # Skip the in-process background thread on fork-based WSGI hosts (e.g.
    # cPanel/LiteSpeed LSAPI, some Passenger configs): a thread alive at
    # fork() time can leave a lock (notably Python's own logging lock) held
    # forever in the child, hanging every request that logs anything. On
    # those hosts, run cleanup_cron.py via a cPanel Cron Job instead and set
    # DISABLE_BACKGROUND_SCHEDULER=1 in the app's environment.
    if not os.environ.get("DISABLE_BACKGROUND_SCHEDULER"):
        _start_scheduler(config)

    logger.info("Application initialized in %s mode", "debug" if app.debug else "production")
    return app


def _start_scheduler(config) -> None:
    global _scheduler
    if _scheduler is not None:
        return

    def sweep():
        cleanup_old_files(config.UPLOAD_FOLDER, config.PROCESSED_FOLDER)
        cutoff = time.time() - (config.FILE_TTL_MINUTES * 60)
        stale = [jid for jid, meta in JOBS.items() if meta["created_at"] < cutoff]
        for jid in stale:
            JOBS.pop(jid, None)

    _scheduler = BackgroundScheduler(daemon=True)
    _scheduler.add_job(sweep, "interval", minutes=config.CLEANUP_INTERVAL_MINUTES)
    _scheduler.start()


def _register_routes(app: Flask, config, logger) -> None:
    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.post("/api/upload")
    @limiter.limit("30 per minute")
    def upload_files():
        files = request.files.getlist("files")
        validate_batch_size(len(files))

        results = []
        for file in files:
            validate_file_size(file)
            real_ext = validate_image(file)

            job_id = uuid.uuid4().hex
            filename = f"{job_id}.{real_ext}"
            upload_path = config.UPLOAD_FOLDER / filename
            file.stream.seek(0)
            file.save(upload_path)

            JOBS[job_id] = {
                "original_filename": file.filename,
                "upload_path": upload_path,
                "processed_path": None,
                "status": "uploaded",
                "created_at": time.time(),
            }

            results.append(
                {
                    "job_id": job_id,
                    "original_filename": file.filename,
                    "preview_url": f"/api/preview/upload/{job_id}",
                }
            )
            logger.info("Uploaded %s -> job %s", file.filename, job_id)

        return jsonify({"files": results})

    @app.post("/api/remove-bg/<job_id>")
    @limiter.limit("30 per minute")
    def remove_bg(job_id: str):
        job = JOBS.get(job_id)
        if not job:
            raise JobNotFoundError()

        bg_mode = request.form.get("bg_mode", "transparent")
        bg_color = request.form.get("bg_color", "#FFFFFF")

        cutout = remove_background(job["upload_path"])

        if bg_mode == "white":
            final_image = apply_white_background(cutout)
        elif bg_mode == "color":
            final_image = apply_color_background(cutout, bg_color)
        elif bg_mode == "blur":
            final_image = apply_blur_background(job["upload_path"], cutout)
        else:
            final_image = cutout

        processed_filename = f"{job_id}.png"
        processed_path = config.PROCESSED_FOLDER / processed_filename
        compress_png(final_image, processed_path)

        job["processed_path"] = processed_path
        job["status"] = "processed"

        logger.info("Processed job %s (mode=%s)", job_id, bg_mode)
        return jsonify(
            {
                "job_id": job_id,
                "processed_url": f"/api/preview/processed/{job_id}",
                "download_url": f"/api/download/{job_id}",
            }
        )

    @app.get("/api/preview/<kind>/<job_id>")
    def preview(kind: str, job_id: str):
        job = JOBS.get(job_id)
        if not job:
            raise JobNotFoundError()

        path = job["upload_path"] if kind == "upload" else job.get("processed_path")
        if not path or not Path(path).exists():
            raise JobNotFoundError("Preview not available yet.")

        return send_file(path)

    @app.get("/api/download/<job_id>")
    @limiter.limit("30 per minute")
    def download(job_id: str):
        job = JOBS.get(job_id)
        if not job or not job.get("processed_path"):
            raise JobNotFoundError("Processed file not available.")

        path = Path(job["processed_path"])
        if not path.exists():
            raise JobNotFoundError("Processed file has expired.")

        original_stem = Path(job["original_filename"]).stem
        download_name = f"{original_stem}-no-bg.png"
        return send_file(path, as_attachment=True, download_name=download_name)

    @app.post("/api/download-zip")
    @limiter.limit("10 per minute")
    def download_zip():
        payload = request.get_json(silent=True) or {}
        job_ids = payload.get("job_ids", [])
        if not job_ids:
            raise ValidationError("No job_ids provided.")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            used_names: set[str] = set()
            for job_id in job_ids:
                job = JOBS.get(job_id)
                if not job or not job.get("processed_path"):
                    continue
                path = Path(job["processed_path"])
                if not path.exists():
                    continue

                stem = Path(job["original_filename"]).stem
                name = f"{stem}-no-bg.png"
                counter = 1
                while name in used_names:
                    name = f"{stem}-no-bg-{counter}.png"
                    counter += 1
                used_names.add(name)
                zf.write(path, arcname=name)

        if not used_names:
            raise JobNotFoundError("None of the requested files are available.")

        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/zip",
            as_attachment=True,
            download_name="background-removed-images.zip",
        )

    @app.delete("/api/job/<job_id>")
    def delete_job(job_id: str):
        job = JOBS.pop(job_id, None)
        if job:
            for key in ("upload_path", "processed_path"):
                path = job.get(key)
                if path and Path(path).exists():
                    Path(path).unlink(missing_ok=True)
        return jsonify({"status": "deleted"})


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline' "
            "https://cdn.jsdelivr.net; script-src 'self' https://cdn.jsdelivr.net; "
            "font-src 'self' https://cdn.jsdelivr.net; object-src 'none'; base-uri 'self'; "
            "frame-ancestors 'self' https://fastclippingpath.com https://www.fastclippingpath.com",
        )
        return response


def _register_error_handlers(app: Flask) -> None:
    logger = get_logger("errors")

    @app.errorhandler(AppError)
    def handle_app_error(exc: AppError):
        return jsonify(exc.to_dict()), exc.status_code

    @app.errorhandler(413)
    def handle_too_large(_exc):
        return jsonify(
            {"error": f"Upload exceeds the {Config.MAX_CONTENT_LENGTH_MB}MB limit.", "code": "file_too_large"}
        ), 413

    @app.errorhandler(404)
    def handle_not_found(_exc):
        return jsonify({"error": "The requested resource was not found.", "code": "not_found"}), 404

    @app.errorhandler(500)
    def handle_server_error(exc):
        logger.error("Unhandled server error: %s", exc)
        return jsonify({"error": "An unexpected server error occurred.", "code": "server_error"}), 500


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=app.debug, use_reloader=False)
