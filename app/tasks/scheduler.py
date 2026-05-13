from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from app.tasks.jobs import enforce_forcetime_job, cleanup_expired_refresh_tokens

def start_scheduler():
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        enforce_forcetime_job,
        trigger=IntervalTrigger(minutes=1),
        id="enforce_forcetime",
        replace_existing=True
    )
    scheduler.add_job(
        cleanup_expired_refresh_tokens,
        trigger=IntervalTrigger(days=1),
        id="cleanup_tokens",
        replace_existing=True)
    scheduler.start()
    return scheduler