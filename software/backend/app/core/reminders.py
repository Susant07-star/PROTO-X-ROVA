"""Async JSON reminder persistence and due-reminder background watcher."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
import json
import logging
from pathlib import Path
import re
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel

logger = logging.getLogger(__name__)

ReminderStatus = Literal["PENDING", "TRIGGERED", "DISMISSED"]
DueReminderCallback = Callable[["ReminderItem"], Awaitable[None]]

_TIME_24H_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class ReminderItem(BaseModel):
    """Persisted reminder schema matching software/config/reminders.json.example."""

    id: str
    time_ts: float
    time_str: str
    message: str
    status: ReminderStatus = "PENDING"


def parse_next_time_24h(time_24h: str, now: datetime | None = None) -> tuple[str, float]:
    """Validate HH:MM (24-hour) and compute the next epoch timestamp."""
    cleaned = time_24h.strip()
    match = _TIME_24H_RE.match(cleaned)
    if not match:
        raise ValueError(f"Invalid 24-hour time {time_24h!r}; expected HH:MM (00:00-23:59)")

    hour, minute = int(match.group(1)), int(match.group(2))
    current = now or datetime.now()
    target = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= current:
        target += timedelta(days=1)
    return cleaned, target.timestamp()


class ReminderManager:
    """Thread/async-safe JSON reminder store with an optional due-reminder watcher."""

    def __init__(
        self,
        storage_path: Path,
        *,
        poll_interval_s: float = 5.0,
        on_due: DueReminderCallback | None = None,
    ) -> None:
        self._path = storage_path
        self._poll_interval_s = poll_interval_s
        self._on_due = on_due
        self._lock = asyncio.Lock()
        self._items: list[ReminderItem] = []
        self._task: asyncio.Task[None] | None = None

    def set_due_callback(self, callback: DueReminderCallback | None) -> None:
        """Attach or replace the async callback invoked when a reminder becomes due."""
        self._on_due = callback

    async def start(self) -> None:
        """Load persisted reminders from disk and start the background watcher."""
        async with self._lock:
            self._items = await asyncio.to_thread(self._load_sync)
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._watch_loop(), name="reminder-watcher")

    async def stop(self) -> None:
        """Cancel the background watcher cleanly."""
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def add(
        self,
        time_24h: str,
        message: str,
        *,
        now: datetime | None = None,
    ) -> ReminderItem:
        """Create and persist a new reminder for the next occurrence of HH:MM."""
        text = message.strip()
        if not text:
            raise ValueError("Reminder message must not be empty")
        time_str, time_ts = parse_next_time_24h(time_24h, now=now)
        item = ReminderItem(
            id=f"rem_{uuid4().hex[:8]}",
            time_ts=time_ts,
            time_str=time_str,
            message=text,
            status="PENDING",
        )
        async with self._lock:
            self._items.append(item)
            await asyncio.to_thread(self._save_sync, list(self._items))
        return item

    async def list_active(self) -> list[ReminderItem]:
        """Return all non-dismissed reminders ordered by scheduled time."""
        async with self._lock:
            active = [r.model_copy() for r in self._items if r.status != "DISMISSED"]
        return sorted(active, key=lambda r: r.time_ts)

    async def dismiss(self, reminder_id: str) -> bool:
        """Mark a reminder as DISMISSED; returns False if the ID does not exist."""
        async with self._lock:
            for idx, item in enumerate(self._items):
                if item.id == reminder_id:
                    self._items[idx] = item.model_copy(update={"status": "DISMISSED"})
                    await asyncio.to_thread(self._save_sync, list(self._items))
                    return True
        return False

    async def check_due_now(self, now_ts: float | None = None) -> list[ReminderItem]:
        """Mark due PENDING reminders as TRIGGERED and invoke the due callback."""
        current_ts = now_ts if now_ts is not None else datetime.now().timestamp()
        due: list[ReminderItem] = []

        async with self._lock:
            changed = False
            for idx, item in enumerate(self._items):
                if item.status == "PENDING" and item.time_ts <= current_ts:
                    updated = item.model_copy(update={"status": "TRIGGERED"})
                    self._items[idx] = updated
                    due.append(updated)
                    changed = True
            if changed:
                await asyncio.to_thread(self._save_sync, list(self._items))

        if due and self._on_due is not None:
            for item in due:
                try:
                    await self._on_due(item)
                except Exception:
                    logger.exception("Due reminder callback failed for %s", item.id)

        return due

    async def _watch_loop(self) -> None:
        while True:
            await self.check_due_now()
            await asyncio.sleep(self._poll_interval_s)

    def _load_sync(self) -> list[ReminderItem]:
        if not self._path.exists():
            return []
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                return []
            return [ReminderItem.model_validate(entry) for entry in raw]
        except Exception:
            logger.warning("Failed to parse reminders file %s; starting empty", self._path)
            return []

    def _save_sync(self, items: list[ReminderItem]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_suffix(".json.tmp")
        payload = json.dumps([item.model_dump() for item in items], indent=2)
        tmp_path.write_text(payload, encoding="utf-8")
        tmp_path.replace(self._path)
