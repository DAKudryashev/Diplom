from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from app.tasks.jobs import enforce_forcetime_job

def start_scheduler():
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        enforce_forcetime_job,
        trigger=IntervalTrigger(minutes=1),
        id="enforce_forcetime",
        replace_existing=True
    )
    scheduler.start()
    return scheduler