import logging
import os
import time
from datetime import UTC, datetime, timedelta

import redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import SessionLocal
from .models import (
    CoopMembership,
    ExpiryDigest,
    GroupOrder,
    Invoice,
    InvoiceReminder,
    JobPost,
    Notification,
    User,
    utc_now,
)

logger = logging.getLogger("kirana.notifications")
POLL_INTERVAL_SECONDS = int(os.getenv("NOTIFICATION_POLL_INTERVAL_SECONDS", "60"))
LOCK_NAME = "kirana:notification-worker:dispatch"


def _queue_notification(
    db: Session,
    user_id: str,
    source_key: str,
    notification_type: str,
    title: str,
    body: str,
    data: dict[str, str | float],
) -> bool:
    exists = db.scalar(
        select(Notification.id).where(
            Notification.user_id == user_id,
            Notification.source_key == source_key,
        )
    )
    if exists:
        return False
    db.add(
        Notification(
            user_id=user_id,
            source_key=source_key,
            type=notification_type,
            title=title,
            body=body[:500],
            data=data,
        )
    )
    return True


def _dispatch_invoice_reminders(db: Session, now: datetime) -> int:
    due_reminders = db.execute(
        select(InvoiceReminder, Invoice)
        .join(Invoice, Invoice.id == InvoiceReminder.invoice_id)
        .where(
            InvoiceReminder.status == "scheduled",
            InvoiceReminder.scheduled_at <= now,
        )
        .with_for_update(skip_locked=True)
    ).all()
    delivered = 0
    for reminder, invoice in due_reminders:
        if invoice.status in {"draft", "paid", "cancelled"}:
            reminder.status = "cancelled"
            continue
        queued = _queue_notification(
            db,
            invoice.owner_id,
            f"invoice-reminder:{reminder.id}",
            "invoice_reminder",
            f"Reminder for invoice {invoice.number}",
            reminder.message,
            {"invoice_id": invoice.id, "reminder_id": reminder.id},
        )
        reminder.status = "sent"
        reminder.sent_at = now
        delivered += int(queued)
    return delivered


def _dispatch_group_cutoff_reminders(db: Session, now: datetime) -> int:
    cutoff_end = now + timedelta(hours=24)
    orders = db.scalars(
        select(GroupOrder).where(
            GroupOrder.status == "open",
            GroupOrder.cutoff_at > now,
            GroupOrder.cutoff_at <= cutoff_end,
        )
    ).all()
    delivered = 0
    for order in orders:
        members = db.scalars(
            select(CoopMembership.user_id).where(
                CoopMembership.group_id == order.group_id
            )
        ).all()
        cutoff_date = order.cutoff_at.date().isoformat()
        for user_id in members:
            delivered += int(
                _queue_notification(
                    db,
                    user_id,
                    f"group-cutoff:{order.id}:{cutoff_date}",
                    "group_order_reminder",
                    f"{order.title} closes soon",
                    f"Add or review your items before {order.cutoff_at:%Y-%m-%d %H:%M} UTC.",
                    {"group_order_id": order.id},
                )
            )
    return delivered


def _dispatch_job_deadline_reminders(db: Session, now: datetime) -> int:
    deadline_end = now + timedelta(hours=24)
    jobs = db.scalars(
        select(JobPost).where(
            JobPost.status == "open",
            JobPost.deadline.is_not(None),
            JobPost.deadline > now,
            JobPost.deadline <= deadline_end,
        )
    ).all()
    delivered = 0
    for job in jobs:
        deadline = job.deadline
        if deadline is None:
            continue
        delivered += int(
            _queue_notification(
                db,
                job.employer_id,
                f"job-deadline:{job.id}:{deadline.date().isoformat()}",
                "job_deadline_reminder",
                f"Applications close soon: {job.title}",
                f"Your job post is scheduled to close at {deadline:%Y-%m-%d %H:%M} UTC.",
                {"job_id": job.id},
            )
        )
    return delivered


def _dispatch_daily_expiry_digests(db: Session, now: datetime) -> int:
    owners = db.scalars(
        select(User).where(
            User.is_active.is_(True),
            User.role.in_({"shop_owner", "vendor"}),
        )
    ).all()
    existing_digests = set(
        db.scalars(
            select(Notification.user_id).where(
                Notification.type == "expiry_digest",
                Notification.source_key == f"expiry-digest:{now.date().isoformat()}",
            )
        ).all()
    )
    delivered = 0
    for owner in owners:
        if owner.id in existing_digests:
            continue
        rows = _urgent_expiry_rows(db, owner, now)
        if not rows:
            continue
        digest_date = now.date()
        digest = db.scalar(
            select(ExpiryDigest).where(
                ExpiryDigest.owner_id == owner.id,
                ExpiryDigest.digest_date == digest_date,
            )
        )
        batch_ids = [row["batch_id"] for row in rows]
        if not digest:
            db.add(
                ExpiryDigest(
                    owner_id=owner.id,
                    digest_date=digest_date,
                    batch_ids=batch_ids,
                )
            )
        delivered += int(
            _queue_notification(
                db,
                owner.id,
                f"expiry-digest:{digest_date.isoformat()}",
                "expiry_digest",
                "Stock needs attention today",
                f"{len(rows)} stock batch(es) are near expiry. Review them and rotate, discount, list, or safely discard.",
                {"batch_count": len(rows)},
            )
        )
    return delivered


def _urgent_expiry_rows(db: Session, owner: User, now: datetime) -> list[dict]:
    from .main import expiry_dashboard

    return [
        row
        for row in expiry_dashboard(owner, db)["items"]
        if row["priority"] in {"red", "orange"}
    ]


def dispatch_due_notifications(now: datetime | None = None) -> dict[str, int]:
    dispatch_time = now or utc_now()
    if dispatch_time.tzinfo is None:
        dispatch_time = dispatch_time.replace(tzinfo=UTC)
    with SessionLocal() as db:
        counts = {
            "invoice_reminders": _dispatch_invoice_reminders(db, dispatch_time),
            "group_order_reminders": _dispatch_group_cutoff_reminders(db, dispatch_time),
            "job_deadline_reminders": _dispatch_job_deadline_reminders(db, dispatch_time),
            "expiry_digests": _dispatch_daily_expiry_digests(db, dispatch_time),
        }
        db.commit()
        return counts


def run_worker() -> None:
    if POLL_INTERVAL_SECONDS < 10:
        raise ValueError("NOTIFICATION_POLL_INTERVAL_SECONDS must be at least 10")
    redis_url = os.getenv("REDIS_URL")
    if not redis_url:
        raise RuntimeError("Set REDIS_URL before running the notification worker.")
    client = redis.Redis.from_url(redis_url, decode_responses=True)
    logger.info("Starting notification worker with %s second interval", POLL_INTERVAL_SECONDS)
    try:
        while True:
            lock = client.lock(LOCK_NAME, timeout=max(300, POLL_INTERVAL_SECONDS * 2))
            try:
                if lock.acquire(blocking=False):
                    try:
                        counts = dispatch_due_notifications()
                        if any(counts.values()):
                            logger.info("Dispatched notifications: %s", counts)
                    finally:
                        lock.release()
            except Exception:
                logger.exception("Notification dispatch failed")
            time.sleep(POLL_INTERVAL_SECONDS)
    finally:
        client.close()


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    run_worker()
