"""Bulk launch manager."""

import time
import threading
from queue import Queue
from database import sqlite_db
from database.models import LaunchRecord


class BulkLaunchManager:
    def __init__(self, launcher, interval_seconds: float = 30.0):
        self.launcher = launcher
        self.interval = interval_seconds
        self.queue: Queue = Queue()
        self._stop = threading.Event()
        self._thread = None

    def enqueue(self, token_id: int, name: str, symbol: str, uri: str, sol_lamports: int):
        self.queue.put({"token_id": token_id, "name": name, "symbol": symbol,
                       "uri": uri, "sol_lamports": sol_lamports})

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            try:
                item = self.queue.get(timeout=1)
            except Exception:
                continue
            try:
                build = self.launcher.build_create_coin_tx(
                    item["name"], item["symbol"], item["uri"], item["sol_lamports"])
                rec = LaunchRecord(token_id=item["token_id"], mint_address=build.mint_public_key,
                                   status="built")
                rid = sqlite_db.add_launch(rec)
                # Real submission only if enabled; here we record built status
                if False:  # placeholder gate; wire to settings in Phase 6
                    pass
                time.sleep(self.interval)
            except Exception as e:
                rec = LaunchRecord(token_id=item["token_id"], status="failed", error=str(e))
                sqlite_db.add_launch(rec)