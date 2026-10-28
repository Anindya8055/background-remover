"""Standalone cleanup entrypoint for hosts where an in-process background
thread isn't safe (see app.py's DISABLE_BACKGROUND_SCHEDULER guard) — namely
cPanel/LiteSpeed LSAPI, where a thread alive at fork() time can deadlock
every request. Run this periodically via a cPanel Cron Job instead:

    */10 * * * * /home/USER/virtualenv/background-remover/3.12/bin/python \\
        /home/USER/background-remover/cleanup_cron.py >> \\
        /home/USER/background-remover/logs/cleanup_cron.log 2>&1

No Flask app, no threads, no scheduler — just one cleanup pass per run.
"""
from __future__ import annotations

from config import Config
from utils.helpers import cleanup_old_files
from utils.logger import configure_logging, get_logger

if __name__ == "__main__":
    Config.ensure_storage_dirs()
    configure_logging(Config.LOG_FOLDER, Config.LOG_LEVEL)
    logger = get_logger(__name__)
    removed = cleanup_old_files(Config.UPLOAD_FOLDER, Config.PROCESSED_FOLDER)
    logger.info("cleanup_cron: removed %d stale file(s)", removed)
