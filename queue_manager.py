"""
Worker Queue & Concurrency Manager
Handles parallel download jobs, prevents mobile OOM on Termux,
and deduplicates in-flight and cached video requests.
"""

import time
import queue
import threading
from typing import Callable
from dataclasses import dataclass

import database
from terminal_ui import (
    log_info, log_queue, log_cache, log_success, log_error,
    log_fetch, log_download, log_upload, log_sqlite, strip_emojis
)
import douyin_core


@dataclass
class DownloadTask:
    user_id: int
    raw_text: str
    callback: Callable[[dict | None, str | None], None]
    progress_callback: Callable[[str], None]
    created_at: float = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = time.time()


class TaskQueueManager:
    """
    Manages task queueing, deduplication, and concurrent processing.
    """
    def __init__(self, max_workers: int = 1):
        self.max_workers = max_workers
        self._queue = queue.Queue()
        self._in_flight: dict[str, list[DownloadTask]] = {}
        self._lock = threading.Lock()
        self._threads = []
        self._running = False

    def start(self):
        """Starts worker threads."""
        self._running = True
        for i in range(self.max_workers):
            t = threading.Thread(target=self._worker_loop, name=f"Worker-{i+1}", daemon=True)
            t.start()
            self._threads.append(t)
        log_info(f"Worker queue initialized with {self.max_workers} concurrent worker(s).")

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

    def submit_task(self, task: DownloadTask) -> int:
        """
        Submits a task.
        Checks for cached records or active in-flight requests.
        Returns the queue position (0 if executing immediately or cached).
        """
        url = douyin_core.extract_url(task.raw_text)
        if not url:
            task.callback(None, "Invalid Douyin URL found in text.")
            return 0

        # Fast video ID resolution
        log_fetch(f"Resolving video ID from target URL: {url}")
        vid = douyin_core.resolve_video_id(url)
        if not vid:
            vid = "unknown"
        else:
            log_fetch(f"Resolved video ID: {vid} for target: {url}")

        # 1. Check SQLite Cache for instant deduplication
        cached = database.get_cached_video(vid)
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

        # Broadcast progress updates
        def notify_all(step_name: str, detail_msg: str):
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
                    "opening": "Connecting to high-speed stream...",
                    "downloading": "Downloading HD video...",
                    "uploading": "Sending video to chat..."
                }
                display_msg = short_map.get(step.lower(), f"{step.capitalize()}...")

                # Detailed technical logging in server terminal
                if step.lower() == "resolving":
                    log_fetch(f"[{worker_name}] Resolving stream endpoints for video {vid}")
                elif step.lower() == "opening":
                    log_fetch(f"[{worker_name}] Connecting to Douyin CDN backend (video: {vid})")
                elif step.lower() == "downloading":
                    log_download(f"[{worker_name}] Streaming video chunks from CDN...")
                elif step.lower() == "uploading":
                    log_upload(f"[{worker_name}] Uploading video stream to Telegram client...")
                else:
                    log_info(f"[{worker_name}] {display_msg}")

                notify_all(step, display_msg)

            result = douyin_core.download_douyin(
                task.raw_text,
                progress_hook=progress_hook
            )

            resolved_vid = result["id"]
            filesize = result.get('filesize', 0)
            size_mb = filesize / (1024 * 1024)
            elapsed = time.time() - start_time
            filepath = result.get("filepath", "")

            is_album = result.get("type") == "album"
            label = "Album" if is_album else "Video"
            log_success(f"[{worker_name}] {label} {resolved_vid} saved in {elapsed:.2f}s | Size: {size_mb:.2f} MB ({filesize:,} bytes)")
            if not is_album:
                log_download(f"[{worker_name}] Output file: {filepath}")
            else:
                log_download(f"[{worker_name}] Output: {len(result.get('images', []))} photos + audio track")

            # Record in SQLite database (sanitized without emojis)
            clean_title = strip_emojis(result.get("title", "")).strip()
            database.record_video(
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
            with self._lock:
                requesters = self._in_flight.pop(vid, [task])
            for req in requesters:
                try:
                    req.callback(None, str(exc))
                except Exception:
                    pass


# Determine concurrency based on environment (1 on mobile/Termux to avoid OOM, 2 on desktop)
default_workers = 1 if douyin_core.is_termux() else 2
queue_manager = TaskQueueManager(max_workers=default_workers)
queue_manager.start()
