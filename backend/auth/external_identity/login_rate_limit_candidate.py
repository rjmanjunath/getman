"""Offline, single-process login rate limiter."""

from collections import deque
from threading import Lock
from time import monotonic
from ipaddress import ip_address
from hashlib import sha256
from math import isfinite


class LoginRateLimiter:

    def __init__(self, *, clock=monotonic):
        self.clock = clock
        self.lock = Lock()
        self.buckets = {}
        self.global_attempts = deque()
        self.window = 60
        self.max_keys = 4096
        self.last_time = None

    def allow(self, username, client_ip):

        if not isinstance(username, str):
            return False

        if not 1 <= len(username) <= 100:
            return False

        if not username.strip():
            return False

        try:
            ip = ip_address(client_ip)

            if getattr(ip, "ipv4_mapped", None):
                ip = ip.ipv4_mapped

            ip = str(ip)

            name = sha256(
                username.strip().casefold().encode("utf-8")
            ).hexdigest()

        except (ValueError, TypeError, UnicodeError):
            return False

        keys = (
            ("username", name),
            ("ip", ip)
        )

        with self.lock:

            now = self.clock()

            if not isfinite(now):
                return False

            if self.last_time is not None:
                if now < self.last_time:
                    return False

            self.last_time = now
            cutoff = now - self.window

            while self.global_attempts:
                if self.global_attempts[0] > cutoff:
                    break
                self.global_attempts.popleft()

            for key in list(self.buckets):
                bucket = self.buckets[key]

                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()

                if not bucket:
                    del self.buckets[key]

            if len(self.global_attempts) >= 120:
                return False

            for key, limit in zip(keys, (5, 20)):
                if len(self.buckets.get(key, ())) >= limit:
                    return False

            missing = sum(
                key not in self.buckets
                for key in keys
            )

            if len(self.buckets) + missing > self.max_keys:
                return False

            for key in keys:
                self.buckets.setdefault(
                    key, deque()
                ).append(now)

            self.global_attempts.append(now)

            return True
