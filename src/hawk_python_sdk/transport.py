import atexit
import logging
import os
import queue
import threading

import requests

logger = logging.getLogger('hawk_python_sdk')

REQUEST_TIMEOUT = 5
QUEUE_SIZE = 100


class Transport:
    """Delivers events from a background thread so the application never waits for the collector"""

    def __init__(self):
        self._reset()
        atexit.register(self.flush)

        if hasattr(os, 'register_at_fork'):
            os.register_at_fork(after_in_child=self._reset)

    def _reset(self):
        self._queue = queue.Queue(QUEUE_SIZE)
        self._lock = threading.Lock()
        self._thread = None

    def send(self, url: str, body: str):
        with self._lock:
            if self._thread is None:
                thread = threading.Thread(target=self._run, name='hawk-sender', daemon=True)
                thread.start()
                self._thread = thread

        try:
            self._queue.put_nowait((url, body))
        except queue.Full:
            logger.warning('[Hawk] Event dropped: too many events are waiting to be sent')

    def flush(self, timeout: float = 5) -> bool:
        """
        Wait until all queued events are sent

        :param timeout: max seconds to wait
        :return: False if some events are still not sent
        """
        with self._queue.all_tasks_done:
            return self._queue.all_tasks_done.wait_for(lambda: not self._queue.unfinished_tasks, timeout)

    def _run(self):
        while True:
            url, body = self._queue.get()
            try:
                self._post(url, body)
            except Exception as e:
                logger.warning('[Hawk] Can\'t send error cause of %s', e)
            finally:
                self._queue.task_done()

    @staticmethod
    def _post(url: str, body: str):
        response = requests.post(
            url,
            data=body,
            headers={'Content-Type': 'application/json'},
            timeout=REQUEST_TIMEOUT
        )

        if response.ok:
            logger.debug('[Hawk] Response: %s', response.text)
        else:
            logger.warning('[Hawk] Collector responded with %s: %s', response.status_code, response.text)


transport = Transport()
