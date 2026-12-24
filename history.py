"""Nhật ký theo ngày địa phương. Mỗi lượt gửi dùng một giao dịch riêng."""
import sqlite3
from contextlib import contextmanager, closing
from datetime import datetime
from pathlib import Path


def today():
    return datetime.now().date().isoformat()


def timestamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


@contextmanager
def open_history(path: Path):
    with closing(sqlite3.connect(path, timeout=8)) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("""CREATE TABLE IF NOT EXISTS verified_chats (
            peer TEXT PRIMARY KEY, conv TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS history (
            day TEXT NOT NULL, peer TEXT NOT NULL, status TEXT NOT NULL,
            updated TEXT NOT NULL, PRIMARY KEY(day, peer)
        )""")
        yield db


def status(db, day, peer):
    row = db.execute("SELECT status FROM history WHERE day=? AND peer=?",
                     (day, peer)).fetchone()
    return row[0] if row else None


def remaining(db, day, targets):
    """Có bất kỳ bản ghi nào trong ngày đều phải bỏ qua, kể cả pending sau mất điện."""
    known = dict(db.execute("SELECT peer, conv FROM verified_chats"))
    done = {r[0] for r in db.execute("SELECT peer FROM history WHERE day=?", (day,))}
    def key(peer):
        if peer.startswith("group:") and peer in known:
            return "group-id:" + known[peer]
        return peer
    return tuple(peer for peer in targets if key(peer) not in done)


def reserve(db, day, peer):
    # Commit TRƯỚC Enter. Nếu mất điện, lần sau không thử gửi lại mù quáng.
    with db:
        result = db.execute("""INSERT INTO history VALUES (?, ?, 'pending', ?)
                               ON CONFLICT(day, peer) DO NOTHING""",
                            (day, peer, timestamp()))
    return result.rowcount == 1


def finish(db, day, peer, result):
    with db:
        db.execute("UPDATE history SET status=?, updated=? WHERE day=? AND peer=?",
                   (result, timestamp(), day, peer))
