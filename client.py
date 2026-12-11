"""Optional standalone client for EpochSignal. pip install requests psutil"""
import json
import logging
import os
import queue
import threading
from pathlib import Path

import requests

LOG = logging.getLogger(__name__)


class TrainingMonitor:
    def __init__(self, base_url, project, version, token=None, target_epochs=None, starting_from=None):
        self.base_url = base_url.rstrip('/') + '/training/api/'
        self.ids = {'project': project, 'version': version}
        self.token = token or os.environ.get('EPOCHSIGNAL_TOKEN', '')
        self.target_epochs = target_epochs
        self.current_epoch = int(starting_from or 0)
        self._reset_pending = (starting_from == 0)
        self._stop = threading.Event()
        self._queue = queue.Queue(maxsize=64)
        self._worker = threading.Thread(target=self._send_loop, daemon=True)
        self._worker.start()
        self._heartbeat_thread = None

    def _post(self, endpoint, data, files=None):
        if not self.token:
            LOG.warning('EpochSignal token not configured; upload skipped')
            return
        try:
            response = requests.post(self.base_url + endpoint, headers={'Authorization': 'Bearer ' + self.token},
                                     data=data, files=files, timeout=(2, 8))
            response.raise_for_status()
        except requests.RequestException as exc:
            LOG.warning('EpochSignal %s failed: %s', endpoint, exc)

    def _send_loop(self):
        while True:
            item = self._queue.get()
            if item is None:
                return
            endpoint, data, images = item
            try:
                if images:
                    from contextlib import ExitStack
                    with ExitStack() as stack:
                        files = {key: stack.enter_context(open(path, 'rb')) for key, path in images.items() if path and Path(path).is_file()}
                        self._post(endpoint, data, files)
                else:
                    self._post(endpoint, data)
            except Exception:
                LOG.exception('EpochSignal upload error')
            finally:
                self._queue.task_done()

    def _enqueue(self, endpoint, data, images=None):
        try:
            self._queue.put_nowait((endpoint, data, images))
        except queue.Full:
            LOG.warning('EpochSignal queue full; update skipped (local training remains unaffected)')

    def log_epoch(self, epoch, metrics, plots=None, preview=None, epoch_seconds=None, status='running'):
        self.current_epoch = int(epoch)
        data = {**self.ids, 'epoch': self.current_epoch, 'metrics': json.dumps(metrics), 'status': status}
        if self._reset_pending:
            data['reset'] = 'true'
            self._reset_pending = False
        if self.target_epochs:
            data['target_epochs'] = self.target_epochs
        if epoch_seconds is not None:
            data['epoch_seconds'] = epoch_seconds
        images = {'plots': plots, 'preview': preview}
        self._enqueue('update/', data, images if any(images.values()) else None)

    def start_heartbeat(self, interval=60):
        if self._heartbeat_thread is not None:
            return
        def loop():
            while not self._stop.is_set():
                data = dict(self.ids)
                try:
                    import psutil
                    data['ram_gb'] = round(psutil.Process().memory_info().rss / 1024**3, 3)
                except ImportError:
                    pass
                self._post('heartbeat/', data)
                self._stop.wait(interval)
        self._heartbeat_thread = threading.Thread(target=loop, daemon=True)
        self._heartbeat_thread.start()

    def stop(self):
        self._stop.set()
