"""File & folder search: a lightweight in-memory name index of $HOME plus path browsing (~/, /)."""

import os
import threading
import time
from bisect import bisect_right

from .fuzzy import normalize

SKIP_DIRS = {"node_modules", "__pycache__", "site-packages", "dist-packages", "snap", "venv"}
MAX_ENTRIES = 250_000
MAX_DEPTH = 8
REINDEX_AFTER = 600  # seconds


class FileIndex:
    def __init__(self, root=None):
        self.root = root or os.path.expanduser("~")
        self._blob = ""  # "\n".join(lowercased names), searched with str.find at C speed
        self._offsets = []  # start offset of each name in _blob
        self._paths = []
        self._is_dir = bytearray()
        self._lock = threading.Lock()
        self._building = False
        self.built_at = 0.0

    def refresh_async(self, force=False):
        if self._building or (not force and time.monotonic() - self.built_at < REINDEX_AFTER):
            return
        self._building = True
        threading.Thread(target=self._build, daemon=True, name="glance-index").start()

    def _build(self):
        try:
            names, paths, dirs = [], [], bytearray()
            queue = [(self.root, 0)]
            # breadth-first, so shallow (usually more relevant) paths come first
            while queue and len(paths) < MAX_ENTRIES:
                next_queue = []
                for path, depth in queue:
                    try:
                        with os.scandir(path) as it:
                            for entry in it:
                                name = entry.name
                                if name.startswith(".") or name in SKIP_DIRS:
                                    continue
                                try:
                                    is_dir = entry.is_dir(follow_symlinks=False)
                                except OSError:
                                    continue
                                names.append(normalize(name))
                                paths.append(entry.path)
                                dirs.append(is_dir)
                                if is_dir and depth < MAX_DEPTH:
                                    next_queue.append((entry.path, depth + 1))
                    except OSError:
                        continue
                queue = next_queue
            offsets, pos = [], 0
            for n in names:
                offsets.append(pos)
                pos += len(n) + 1
            with self._lock:
                self._blob = "\n".join(names)
                self._offsets, self._paths, self._is_dir = offsets, paths, dirs
            self.built_at = time.monotonic()
        finally:
            self._building = False

    def __len__(self):
        return len(self._paths)

    def search(self, query, limit=5):
        q = normalize(query.strip())
        if len(q) < 2 or "\n" in q:
            return []
        with self._lock:
            blob, offsets, paths, is_dir = self._blob, self._offsets, self._paths, self._is_dir
        seen, scored = set(), []
        pos = blob.find(q)
        while pos >= 0 and len(scored) < 3000:
            i = bisect_right(offsets, pos) - 1
            if i not in seen:
                seen.add(i)
                start = offsets[i]
                end = offsets[i + 1] - 1 if i + 1 < len(offsets) else len(blob)
                name = blob[start:end]
                at = pos - start
                if name == q or (name.rsplit(".", 1)[0] == q):
                    s = 100
                elif at == 0:
                    s = 90
                elif not name[at - 1].isalnum():
                    s = 80
                else:
                    s = 65
                s -= paths[i].count("/") * 1.5 + len(name) * 0.05
                if is_dir[i]:
                    s += 3
                scored.append((s, paths[i], bool(is_dir[i])))
            pos = blob.find(q, pos + 1)
        scored.sort(key=lambda r: -r[0])
        return [(p, d) for _, p, d in scored[:limit]]


def is_path_query(query):
    return query.startswith(("/", "~"))


def browse(query, limit=40):
    """Ulauncher-style file browser: '~/Doc' lists matching entries in ~."""
    expanded = os.path.expanduser(query)
    if expanded.endswith("/") or expanded == "":
        folder, prefix = expanded or "/", ""
    else:
        folder, prefix = os.path.split(expanded)
    if not os.path.isdir(folder):
        return []
    prefix_l = prefix.lower()
    out = []
    try:
        with os.scandir(folder) as it:
            for entry in it:
                name = entry.name
                if name.startswith(".") and not prefix.startswith("."):
                    continue
                nl = name.lower()
                if prefix_l and prefix_l not in nl:
                    continue
                try:
                    is_dir = entry.is_dir()
                except OSError:
                    is_dir = False
                rank = (0 if nl.startswith(prefix_l) else 1, 0 if is_dir else 1, nl)
                out.append((rank, entry.path, is_dir))
    except OSError:
        return []
    out.sort()
    return [(p, d) for _, p, d in out[:limit]]
