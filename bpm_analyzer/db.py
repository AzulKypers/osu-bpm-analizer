import json
import os
import sqlite3
import time

from .platform_utils import data_dir
from dataclasses import asdict

from .core import Result, Segment

ENGINE_VERSION = 6

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS songs (
    id        INTEGER PRIMARY KEY,
    path      TEXT UNIQUE NOT NULL,
    name      TEXT NOT NULL,
    added_at  REAL NOT NULL,
    opened_at REAL NOT NULL,
    in_library INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS analyses (
    id         INTEGER PRIMARY KEY,
    song_id    INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    file_size  INTEGER NOT NULL,
    file_mtime REAL NOT NULL,
    params_key TEXT NOT NULL,
    engine     INTEGER NOT NULL,
    duration   REAL NOT NULL,
    main_bpm   REAL,
    segments   TEXT NOT NULL,
    created_at REAL NOT NULL,
    elapsed    REAL,
    UNIQUE (song_id, params_key, engine)
);
CREATE TABLE IF NOT EXISTS normalizations (
    id         INTEGER PRIMARY KEY,
    map_path   TEXT NOT NULL,
    out_path   TEXT NOT NULL,
    ref_bpm    REAL NOT NULL,
    mode       TEXT NOT NULL,
    source     TEXT NOT NULL,
    reds       INTEGER NOT NULL,
    greens     INTEGER NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_songs_opened ON songs(opened_at DESC);
CREATE INDEX IF NOT EXISTS idx_norm_created ON normalizations(created_at DESC);
"""


def default_path():
    d = data_dir()
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, 'library.db')


def params_key(p):
    return (f'c{p.prior_center:g}|s{p.switch_penalty:.4g}|{p.min_bpm:g}-{p.max_bpm:g}'
            + ('|live' if p.live else '') + (f'|x{p.octave:g}' if p.octave != 1.0 else ''))


class Database:
    def __init__(self, path=None):
        self.path = path or default_path()
        self.con = sqlite3.connect(self.path)
        self.con.row_factory = sqlite3.Row
        self.con.execute('PRAGMA foreign_keys = ON')
        self.con.execute('PRAGMA journal_mode = WAL')
        self.con.executescript(SCHEMA)
        self.con.commit()

    def close(self):
        try:
            self.con.close()
        except sqlite3.Error:
            pass

    def get(self, key, default=None):
        row = self.con.execute('SELECT value FROM settings WHERE key = ?', (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row['value'])
        except ValueError:
            return default

    def set(self, key, value):
        self.con.execute('INSERT INTO settings(key, value) VALUES(?, ?) '
                         'ON CONFLICT(key) DO UPDATE SET value = excluded.value', (key, json.dumps(value)))
        self.con.commit()

    def touch_song(self, path, name):
        now = time.time()
        self.con.execute('INSERT INTO songs(path, name, added_at, opened_at, in_library) VALUES(?, ?, ?, ?, 1) '
                         'ON CONFLICT(path) DO UPDATE SET opened_at = excluded.opened_at, name = excluded.name, '
                         'in_library = 1', (path, name, now, now))
        self.con.commit()
        return self.con.execute('SELECT id FROM songs WHERE path = ?', (path,)).fetchone()['id']

    def library(self):
        return [r['path'] for r in self.con.execute(
            'SELECT path FROM songs WHERE in_library = 1 ORDER BY added_at')]

    def remove_from_library(self, path):
        self.con.execute('UPDATE songs SET in_library = 0 WHERE path = ?', (path,))
        self.con.commit()

    def clear_library(self):
        self.con.execute('UPDATE songs SET in_library = 0')
        self.con.commit()

    def history(self, limit=500):
        return self.con.execute(
            'SELECT s.path, s.name, s.opened_at, a.main_bpm, a.duration, a.segments, a.created_at '
            'FROM songs s LEFT JOIN analyses a ON a.id = '
            '(SELECT id FROM analyses WHERE song_id = s.id ORDER BY created_at DESC LIMIT 1) '
            'ORDER BY s.opened_at DESC LIMIT ?', (limit,)).fetchall()

    @staticmethod
    def _stat(path):
        st = os.stat(path)
        return st.st_size, round(st.st_mtime, 3)

    def cached(self, path, p):
        try:
            size, mtime = self._stat(path)
        except OSError:
            return None
        row = self.con.execute(
            'SELECT a.* FROM analyses a JOIN songs s ON s.id = a.song_id '
            'WHERE s.path = ? AND a.params_key = ? AND a.engine = ? AND a.file_size = ? AND a.file_mtime = ?',
            (path, params_key(p), ENGINE_VERSION, size, mtime)).fetchone()
        if row is None:
            return None
        segs = [Segment(**d) for d in json.loads(row['segments'])]
        return Result(path, row['duration'], segs)

    def store(self, path, name, p, res, elapsed=None):
        try:
            size, mtime = self._stat(path)
        except OSError:
            return
        sid = self.touch_song(path, name)
        segs = json.dumps([asdict(s) for s in res.segments])
        main = res.main_bpm if res.segments else None
        self.con.execute(
            'INSERT INTO analyses(song_id, file_size, file_mtime, params_key, engine, duration, main_bpm, segments, '
            'created_at, elapsed) VALUES(?,?,?,?,?,?,?,?,?,?) '
            'ON CONFLICT(song_id, params_key, engine) DO UPDATE SET file_size = excluded.file_size, '
            'file_mtime = excluded.file_mtime, duration = excluded.duration, main_bpm = excluded.main_bpm, '
            'segments = excluded.segments, created_at = excluded.created_at, elapsed = excluded.elapsed',
            (sid, size, mtime, params_key(p), ENGINE_VERSION, res.duration, main, segs, time.time(), elapsed))
        self.con.commit()

    def clear_cache(self):
        n = self.con.execute('SELECT COUNT(*) FROM analyses').fetchone()[0]
        self.con.execute('DELETE FROM analyses')
        self.con.commit()
        return n

    def clear_history(self):
        self.con.execute('DELETE FROM songs WHERE in_library = 0')
        self.con.execute('DELETE FROM normalizations')
        self.con.commit()

    def stats(self):
        q = lambda sql: self.con.execute(sql).fetchone()[0]
        return {'songs': q('SELECT COUNT(*) FROM songs'), 'analyses': q('SELECT COUNT(*) FROM analyses'),
                'normalizations': q('SELECT COUNT(*) FROM normalizations'),
                'size': os.path.getsize(self.path) if os.path.exists(self.path) else 0}

    def add_normalization(self, map_path, out_path, ref_bpm, mode, source, reds, greens):
        self.con.execute('INSERT INTO normalizations(map_path, out_path, ref_bpm, mode, source, reds, greens, '
                         'created_at) VALUES(?,?,?,?,?,?,?,?)',
                         (map_path, out_path, ref_bpm, mode, source, reds, greens, time.time()))
        self.con.commit()

    def normalizations(self, limit=500):
        return self.con.execute('SELECT * FROM normalizations ORDER BY created_at DESC LIMIT ?',
                                (limit,)).fetchall()
