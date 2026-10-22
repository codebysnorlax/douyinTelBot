"""
Worker Queue & Concurrency Manager
Handles parallel download jobs, in-flight request deduplication,
and dynamic worker scaling based on platform memory limits.
"""

import time
import queue
import threading
from typing import Callable, Any
from dataclasses import dataclass

from src.system import env
from src.system.ui import (
    log_info, log_queue, log_cache, log_success, log_error,
    log_fetch, log_download, log_upload, log_sqlite, strip_emojis,
    terminal_step, TAG_FETCH, TAG_WARNING
)
from src.storage import db


@dataclass
class DownloadTask:
    user_id: int
    raw_text: str
    callback: Callable[[dict | None, str | None], None]
    progress_callback: Callable[[str], None]
    created_at: float | None = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = time.time()


class TaskQueueManager:
    """
    Manages task queueing, deduplication, and worker concurrency.
    Dynamically sizes workers according to system memory and platform limits.
    """
    def __init__(self, max_workers: int | None = None):
        self.max_workers = max_workers or env.get_recommended_workers()
        self._queue = queue.Queue()
        self._in_flight: dict[str, list[DownloadTask]] = {}
        self._lock = threading.Lock()
        self._threads: list[threading.Thread] = []
        self._running = False
        self._downloader: Callable[[str, Any], dict] | None = None

    def set_downloader(self, downloader_fn: Callable[[str, Any], dict]):
        """Sets the downloader function to invoke for processing tasks."""
        self._downloader = downloader_fn

    def start(self):
        """Starts worker threads if not already running."""
        with self._lock:
            if self._running:
                return
            self._running = True
            for i in range(self.max_workers):
                t = threading.Thread(target=self._worker_loop, name=f"Worker-{i+1}", daemon=True)
                t.start()
                self._threads.append(t)
            log_info(f"Worker queue initialized with {self.max_workers} concurrent worker(s) [{env.get_platform_name()}].")

    def stop(self):
        """Signals worker threads to stop."""
        self._running = False

    def get_stats(self) -> dict:
        """Returns real-time queue and worker execution metrics."""
        with self._lock:
            in_flight_targets = len(self._in_flight)
            in_flight_users = sum(len(tasks) for tasks in self._in_flight.values())
        return {
            "max_workers": self.max_workers,
            "queue_depth": self._queue.qsize(),
            "in_flight_targets": in_flight_targets,
            "in_flight_users": in_flight_users,
        }

    def submit_task(self, task: DownloadTask, parser_extract_url=None, parser_resolve_id=None) -> int:
        """
        Submits a download task with database and in-flight deduplication.
        Returns the queue position (0 if executing immediately or cached).
        """
        # Lazy imports if not passed
        if parser_extract_url is None or parser_resolve_id is None:
            from src.core import parser
            parser_extract_url = parser.extract_url
            parser_resolve_id = parser.resolve_video_id

        url = parser_extract_url(task.raw_text)
        if not url:
            task.callback(None, "Invalid Douyin URL found in text.")
            return 0

        # Video ID resolution
        with terminal_step(f"Resolving video ID from target URL: {url}", tag=TAG_FETCH) as step:
            vid = parser_resolve_id(url)
            if not vid:
                vid = "unknown"
                step.complete(f"Could not resolve video ID from: {url}", tag=TAG_WARNING)
            else:
                step.complete(f"Resolved video ID: {vid} for target: {url}", tag=TAG_FETCH)

        # 1. Check SQLite Cache for instant deduplication
        cached = db.get_cached_video(vid)
        if cached and cached.get("telegram_file_id"):
            log_cache(f"Cache HIT [SQLite] video_id: {vid} -> Telegram file_id: {cached['telegram_file_id'][:25]}...")
            is_album = cached.get("format") == "Photo Album" or cached["telegram_file_id"].startswith("{")
            task.callback({
                "type": "album" if is_album else "video",
                "id": vid,
                "title": cached["title"],
                "filesize": cached["filesize"],
                "telegram_file_id": cached["telegram_file_id"],
                "format": cached.get("format", "MP4"),
                "quality": cached.get("quality", "HD"),
                "cached": True
            }, None)
            return 0
        elif vid != "unknown":
            log_cache(f"Cache MISS [SQLite] video_id: {vid} (initiating fresh download pipeline)")

        # 2. Check if this exact video ID is currently in-flight
        with self._lock:
            if vid != "unknown" and vid in self._in_flight:
                log_queue(f"Deduplication merge: video_id: {vid} already in-flight. Merged User ID: {task.user_id}")
                self._in_flight[vid].append(task)
                task.progress_callback("Video is currently being downloaded...")
                return len(self._in_flight[vid])

            # New task
            if vid != "unknown":
                self._in_flight[vid] = [task]

        self._queue.put((vid, task))
        q_size = self._queue.qsize()
        log_queue(f"Task queued [User: {task.user_id}] [Video: {vid}] [Queue Depth: {q_size}]")
        return q_size

    def _worker_loop(self):
        """Background worker thread processing tasks sequentially."""
        while self._running:
            try:
                vid, task = self._queue.get(timeout=1.0)
            except queue.Empty:
                continue

            try:
                self._process_task(vid, task)
            except Exception as e:
                log_error(f"Worker unhandled error: {e}")
            finally:
                self._queue.task_done()

    def _process_task(self, vid: str, task: DownloadTask):
        """Executes download and notifies all attached requesters."""
        worker_name = threading.current_thread().name
        start_time = time.time()
        log_download(f"[{worker_name}] Starting task execution for video ID: {vid} (User ID: {task.user_id})")

        def notify_all(detail_msg: str):
            with self._lock:
                tasks_to_notify = self._in_flight.get(vid, [task])
            for t in tasks_to_notify:
                try:
                    t.progress_callback(detail_msg)
                except Exception:
                    pass

        try:
            def progress_hook(step, msg):
                short_map = {
                    "resolving": "Resolving video details...",
                    "opening": "Connecting to stream...",
                    "downloading": "Downloading HD media...",
                    "uploading": "Sending media to chat..."
                }
                display_msg = short_map.get(step.lower(), f"{step.capitalize()}...")
                notify_all(display_msg)

            if not self._downloader:
                from src.core import engine
                self._downloader = engine.download_douyin

            result = self._downloader(task.raw_text, progress_hook=progress_hook)

            resolved_vid = result["id"]
            filesize = result.get('filesize', 0)
            size_mb = filesize / (1024 * 1024)
            elapsed = time.time() - start_time

            is_album = result.get("type") == "album"
            label = "Album" if is_album else "Video"
            log_success(f"[{worker_name}] {label} {resolved_vid} saved in {elapsed:.2f}s | Size: {size_mb:.2f} MB")

            # Record in SQLite database
            clean_title = strip_emojis(result.get("title", "")).strip()
            db.record_video(
                video_id=resolved_vid,
                url=result.get("stream_url", ""),
                title=clean_title,
                filesize=filesize,
                width=result.get("width", 0),
                height=result.get("height", 0),
                duration=result.get("duration", 0.0),
                quality=result.get("quality", "HD"),
                codec=result.get("codec", "H264/AAC"),
                format=result.get("format", "MP4"),
                bitrate=result.get("bitrate", 0)
            )
            log_sqlite(f"[{worker_name}] Recorded {label.lower()} {resolved_vid} metadata into SQLite DB")

            # Deliver result to all waiting requesters
            with self._lock:
                requesters = self._in_flight.pop(vid, [task])
                if resolved_vid != vid and resolved_vid in self._in_flight:
                    requesters.extend(self._in_flight.pop(resolved_vid, []))

            for req in requesters:
                try:
                    req.callback(result, None)
                except Exception as e:
                    log_error(f"Error calling task callback: {e}")

        except Exception as exc:
            log_error(f"Failed video {vid}: {exc}")
            try:
                from src.storage import errors_db
                import traceback
                errors_db.record_error(
                    error_type="WorkerDownloadError",
                    message=str(exc),
                    traceback_str=traceback.format_exc(),
                    module="queue_worker",
                    user_id=task.user_id,
                    video_id=vid
                )
            except Exception:
                pass

            with self._lock:
                requesters = self._in_flight.pop(vid, [task])
            for req in requesters:
                try:
                    req.callback(None, str(exc))
                except Exception:
                    pass


# Global singleton instance (auto-detected concurrency)
queue_manager = TaskQueueManager()
