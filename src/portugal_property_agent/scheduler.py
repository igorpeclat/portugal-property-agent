"""Scheduler for automated property scans."""

import asyncio
import logging
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from portugal_property_agent.agent import PropertyAgent
from portugal_property_agent.config import get_settings

logger = logging.getLogger(__name__)


class PropertyScheduler:
    """Scheduler for automated property monitoring."""

    def __init__(self) -> None:
        """Initialize scheduler."""
        self.settings = get_settings()
        self.agent = PropertyAgent(self.settings)
        self.scheduler = AsyncIOScheduler()
        self._running = False

    async def start(self) -> None:
        """Start the scheduler."""
        await self.agent.startup()

        # Parse cron expression (e.g., "0 */6 * * *" = every 6 hours)
        cron_parts = self.settings.schedule_cron.split()
        if len(cron_parts) == 5:
            trigger = CronTrigger(
                minute=cron_parts[0],
                hour=cron_parts[1],
                day=cron_parts[2],
                month=cron_parts[3],
                day_of_week=cron_parts[4],
            )
        else:
            # Default: every 6 hours
            trigger = CronTrigger(minute="0", hour="*/6")

        # Schedule main scan job
        self.scheduler.add_job(
            self._run_scan_job,
            trigger,
            id="property_scan",
            name="Property Scan",
            replace_existing=True,
        )

        # Schedule daily report at 9 AM
        self.scheduler.add_job(
            self._run_daily_report_job,
            CronTrigger(hour="9", minute="0"),
            id="daily_report",
            name="Daily Report",
            replace_existing=True,
        )

        self.scheduler.start()
        self._running = True

        logger.info(f"Scheduler started with cron: {self.settings.schedule_cron}")
        logger.info("Jobs scheduled:")
        for job in self.scheduler.get_jobs():
            logger.info(f"  - {job.name}: {job.trigger}")

    async def stop(self) -> None:
        """Stop the scheduler."""
        self.scheduler.shutdown(wait=False)
        await self.agent.shutdown()
        self._running = False
        logger.info("Scheduler stopped")

    async def _run_scan_job(self) -> None:
        """Run scheduled property scan."""
        logger.info(f"Starting scheduled scan at {datetime.now()}")
        try:
            report = await self.agent.run_scan(send_notifications=True)
            logger.info(
                f"Scheduled scan complete: "
                f"{len(report.new_listings)} new, "
                f"{len(report.top_opportunities)} opportunities"
            )
        except Exception as e:
            logger.error(f"Scheduled scan failed: {e}")

    async def _run_daily_report_job(self) -> None:
        """Run daily report job."""
        logger.info(f"Generating daily report at {datetime.now()}")
        try:
            await self.agent.send_daily_report()
            logger.info("Daily report sent")
        except Exception as e:
            logger.error(f"Daily report failed: {e}")

    async def run_forever(self) -> None:
        """Run scheduler forever."""
        await self.start()

        # Run initial scan
        logger.info("Running initial scan...")
        await self._run_scan_job()

        try:
            while self._running:
                await asyncio.sleep(60)  # Check every minute
        except KeyboardInterrupt:
            logger.info("Received shutdown signal")
        finally:
            await self.stop()


async def run_scheduler() -> None:
    """Run the property scheduler."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    scheduler = PropertyScheduler()
    await scheduler.run_forever()


if __name__ == "__main__":
    asyncio.run(run_scheduler())
