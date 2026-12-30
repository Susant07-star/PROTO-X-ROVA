"""Camera frame hub supporting browser uploads, local webcam, IP/ESP32-CAM MJPEG, and /video_feed."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import AsyncIterator
from io import BytesIO
import logging
import time

import httpx
from PIL import Image

from app.core.state import RobotStateStore

logger = logging.getLogger(__name__)

_JPEG_SOI = b"\xff\xd8"
_JPEG_EOI = b"\xff\xd9"


def _normalize_jpeg(raw: bytes, max_width: int) -> bytes:
    """Validate image bytes and downscale to <= max_width JPEG if needed."""
    with Image.open(BytesIO(raw)) as img:
        is_jpeg = (img.format or "").upper() == "JPEG"
        if is_jpeg and img.width <= max_width:
            return raw
        rgb = img.convert("RGB")
        if rgb.width > max_width:
            ratio = max_width / float(rgb.width)
            new_size = (max_width, max(1, round(rgb.height * ratio)))
            rgb = rgb.resize(new_size, Image.Resampling.LANCZOS)
        out = BytesIO()
        rgb.save(out, format="JPEG", quality=80)
        return out.getvalue()


def _create_placeholder_jpeg() -> bytes:
    """Generate a compact valid JPEG placeholder for /video_feed before frames arrive."""
    img = Image.new("RGB", (320, 180), color=(15, 23, 42))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=75)
    return buf.getvalue()


class VisionHub:
    """Centralized latest-JPEG frame store and MJPEG streamer."""

    def __init__(
        self,
        state: RobotStateStore,
        *,
        source: str = "browser",
        camera_index: int = 0,
        max_width: int = 640,
        target_fps: float = 1.0,
    ) -> None:
        self._state = state
        self._source = source.strip() or "browser"
        self._camera_index = camera_index
        self._max_width = max_width
        self._target_fps = max(0.2, target_fps)

        self._latest_frame: bytes | None = None
        self._last_frame_ts: float = 0.0
        self._frame_seq: int = 0
        self._condition = asyncio.Condition()
        self._capture_task: asyncio.Task[None] | None = None
        self._placeholder_jpeg: bytes | None = None

    @property
    def source(self) -> str:
        return self._source

    @property
    def last_frame_ts(self) -> float:
        return self._last_frame_ts

    def get_latest_frame(self) -> bytes | None:
        """Return the latest stored JPEG frame bytes, or None if unavailable."""
        return self._latest_frame

    def get_placeholder_frame(self) -> bytes:
        if self._placeholder_jpeg is None:
            self._placeholder_jpeg = _create_placeholder_jpeg()
        return self._placeholder_jpeg

    async def start(self) -> None:
        """Configure camera source and start background pull loop for webcam/MJPEG URLs."""
        self._state.update(camera_source=self._source, camera_connected=False)
        lowered = self._source.lower()
        if lowered == "webcam":
            self._capture_task = asyncio.create_task(self._webcam_loop(), name="vision-webcam")
        elif lowered.startswith(("http://", "https://")):
            self._capture_task = asyncio.create_task(self._mjpeg_pull_loop(), name="vision-mjpeg")

    async def stop(self) -> None:
        """Stop any background capture loop cleanly."""
        if self._capture_task is not None:
            self._capture_task.cancel()
            try:
                await self._capture_task
            except asyncio.CancelledError:
                pass
            self._capture_task = None
        self._state.update(camera_connected=False)

    async def update_frame(self, raw_bytes: bytes) -> bytes:
        """Validate/resize incoming frame bytes, store as latest JPEG, and notify consumers."""
        if not raw_bytes:
            raise ValueError("Empty frame payload")
        normalized = await asyncio.to_thread(_normalize_jpeg, raw_bytes, self._max_width)
        self._latest_frame = normalized
        self._last_frame_ts = time.time()
        self._frame_seq += 1
        self._state.update(camera_connected=True)
        async with self._condition:
            self._condition.notify_all()
        return normalized

    async def update_frame_b64(self, jpeg_b64: str) -> bytes:
        """Decode base64 JPEG (with optional data URI prefix) and store it."""
        payload = jpeg_b64.split(",", 1)[1] if "," in jpeg_b64 else jpeg_b64
        raw = base64.b64decode(payload, validate=True)
        return await self.update_frame(raw)

    async def mjpeg_stream(self, *, max_fps: float = 10.0) -> AsyncIterator[bytes]:
        """Yield multipart/x-mixed-replace JPEG frames for GET /video_feed."""
        min_interval = 1.0 / max(1.0, max_fps)
        last_sent_seq = -1

        while True:
            frame = self._latest_frame or self.get_placeholder_frame()
            last_sent_seq = self._frame_seq
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(frame)}\r\n\r\n".encode("ascii")
                + frame
                + b"\r\n"
            )
            await asyncio.sleep(min_interval)

            async with self._condition:
                try:
                    await asyncio.wait_for(
                        self._condition.wait_for(lambda: self._frame_seq != last_sent_seq),
                        timeout=1.0,
                    )
                except asyncio.TimeoutError:
                    # Periodically re-yield latest/placeholder frame to keep stream responsive
                    continue

    async def _webcam_loop(self) -> None:
        try:
            import cv2  # type: ignore[import-not-found]
        except ImportError:
            logger.warning("CAMERA_SOURCE=webcam requested, but opencv-python is not installed")
            return

        cap = await asyncio.to_thread(cv2.VideoCapture, self._camera_index)
        if not cap.isOpened():
            logger.warning("Failed to open local webcam index %s", self._camera_index)
            cap.release()
            return

        interval = max(0.05, 1.0 / max(self._target_fps, 5.0))
        try:
            while True:
                ok, frame = await asyncio.to_thread(cap.read)
                if not ok:
                    self._state.update(camera_connected=False)
                    await asyncio.sleep(0.5)
                    continue
                encoded_ok, buf = await asyncio.to_thread(
                    cv2.imencode,
                    ".jpg",
                    frame,
                    [int(cv2.IMWRITE_JPEG_QUALITY), 80],
                )
                if encoded_ok:
                    await self.update_frame(buf.tobytes())
                await asyncio.sleep(interval)
        finally:
            await asyncio.to_thread(cap.release)
            self._state.update(camera_connected=False)

    async def _mjpeg_pull_loop(self) -> None:
        timeout = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
        while True:
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    async with client.stream("GET", self._source) as resp:
                        resp.raise_for_status()
                        buf = bytearray()
                        async for chunk in resp.aiter_bytes(chunk_size=4096):
                            buf.extend(chunk)
                            while True:
                                start = buf.find(_JPEG_SOI)
                                if start == -1:
                                    buf.clear()
                                    break
                                if start > 0:
                                    del buf[:start]
                                end = buf.find(_JPEG_EOI, 2)
                                if end == -1:
                                    break
                                jpeg = bytes(buf[: end + 2])
                                del buf[: end + 2]
                                try:
                                    await self.update_frame(jpeg)
                                except Exception:
                                    logger.debug("Skipping malformed frame from %s", self._source)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._state.update(camera_connected=False)
                logger.warning("MJPEG stream %s disconnected (%s); retrying in 2s", self._source, exc)
                await asyncio.sleep(2.0)
