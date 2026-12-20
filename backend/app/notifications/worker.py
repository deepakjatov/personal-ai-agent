"""Run Gmail checks and push delivery independently of connected browsers."""
import asyncio
import logging
import time
from contextlib import asynccontextmanager

from app.database import Config, database, migrate
from app.notifications import inbox, push, queue

log = logging.getLogger(__name__)


def scan_one(db, config):
    job = queue.claim_monitor(db)
    if not job:
        return False
    try:
        page = inbox.check_mail(db, config, job)
        queue.save_page(db, config, job, *page)
    except Exception as exc:
        # Provider errors can contain mailbox data or tokens. Log the exception type only.
        log.warning("Inbox check failed (%s). Will retry.", type(exc).__name__)
        queue.retry_monitor(db, job)
    return True


def deliver_one(db, config):
    job = queue.claim_delivery(db)
    if not job:
        return False
    try:
        status = push.send(config, job.encrypted_subscription, job.category, str(job.notification_id))
    except Exception as exc:
        log.warning("Push delivery failed (%s).", type(exc).__name__)
        status = 503
    queue.finish_delivery(db, job, status)
    return True


async def run_loop(stop, operation, db, config):
    next_cleanup = 0
    while not stop.is_set():
        try:
            if operation is deliver_one and time.monotonic() >= next_cleanup:
                await asyncio.to_thread(queue.cleanup, db)
                next_cleanup = time.monotonic() + 3600
            if await asyncio.to_thread(operation, db, config):
                continue
        except Exception as exc:
            log.warning("Notification worker unavailable (%s). Will retry.", type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=5)
        except TimeoutError:
            pass


@asynccontextmanager
async def workers(db, config):
    stop = asyncio.Event()
    async with asyncio.TaskGroup() as tasks:
        for operation in (scan_one, deliver_one):
            tasks.create_task(run_loop(stop, operation, db, config))
        try:
            yield
        finally:
            stop.set()


async def main():
    config = Config.load()
    db = database(config)
    try:
        migrate(db)
        async with workers(db, config):
            await asyncio.Event().wait()
    finally:
        db.dispose()


if __name__ == "__main__":
    asyncio.run(main())
