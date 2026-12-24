"""TikTok Streak • một lượt cho mỗi lần gọi, lịch do Windows quản lý."""
import argparse
import logging
import random
import re
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as BrowserError, sync_playwright

import dom
import history
import contacts

ROOT = Path(__file__).resolve().parent
PROFILE = ROOT / "tiktok_profile"
LOG = logging.getLogger("streak")
TEXT = "Hi"
READ_TEXT = "e => ('value' in e ? e.value : e.innerText).replace(/[\\u200b\\ufeff]/g, '').trim()"
EMPTY_TEXT = "e => !('value' in e ? e.value : e.innerText).replace(/[\\u200b\\ufeff\\r\\n]/g, '')"


def setup_logging():
    LOG.setLevel(logging.INFO)
    handlers = [RotatingFileHandler(ROOT / "tiktok_streak.log", maxBytes=2_000_000,
                                    backupCount=4, encoding="utf-8")]
    if sys.stdout is not None:  # pythonw.exe không có console.
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="replace")
        handlers.append(logging.StreamHandler(sys.stdout))
    for handler in handlers:
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s",
                                               datefmt="%Y-%m-%d %H:%M:%S"))
        LOG.addHandler(handler)


@contextmanager
def single_instance():
    # Khoá do hệ điều hành giữ, tự nhả khi tiến trình kết thúc bất thường.
    with (ROOT / ".run.lock").open("a+b") as f:
        f.seek(0)
        if sys.platform == "win32":
            import msvcrt
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise dom.Halt("Có lượt khác đang chạy hoặc không khoá được hồ sơ.") from exc
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def key(row):
    return row["peer"] or row["avatar"]


class Inbox:
    def __init__(self, page, db, send):
        self.page, self.db, self.send = page, db, send
        self.limited = False
        self.attempted = False
        self.errors = 0
        self.confirmed = 0
        self.eligible = 0
        self.rows = dom.visible(page, dom.ROW)
        page.on("response", self.on_response)

    def on_response(self, response):
        host = urlsplit(response.url).hostname or ""
        if response.status == 429 and (host == "tiktok.com" or host.endswith(".tiktok.com")):
            self.limited = True

    def check(self):
        if self.send and (ROOT / ".paused").exists():
            raise dom.Halt("Đã tắt lịch từ khay hệ thống. Dừng lượt gửi.")
        dom.guard(self.page, self.limited)

    def wait_ready(self, timeout=30):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            self.check()
            if self.rows.count() or dom.visible(self.page, dom.EMPTY).count():
                self.page.wait_for_timeout(700)
                self.check()
                return
            self.page.wait_for_timeout(350)
        raise dom.Halt("Không thấy danh sách chat. Chạy --login, kiểm tra mạng và ROW trong dom.py.")

    def find(self, token):
        matches = [(i, r) for i, r in enumerate(dom.inspect_nodes(self.rows))
                   if key(r) == token and not r["group"] and r["streak"]]
        if len(matches) != 1:
            raise ValueError("Không còn đúng một dòng chat có chuỗi khớp.")
        return matches[0]

    def identity(self, token, row):
        return dom.current_peer(self.page, row)

    def history_key(self, peer):
        return peer

    def verify(self, token, peer):
        self.check()
        _, row = self.find(token)
        if self.identity(token, row) != peer:
            raise dom.Halt(f"{peer} • Người nhận thay đổi, dừng để tránh gửi nhầm.")

    def open_chat(self, token):
        index, _ = self.find(token)
        item = self.rows.nth(index)
        nickname = item.locator(dom.NICKNAME)
        (nickname if nickname.count() == 1 else item).click(timeout=4000)
        self.page.wait_for_timeout(450)
        until = time.monotonic() + 6
        while time.monotonic() < until:
            self.check()
            _, row = self.find(token)
            peer = self.identity(token, row)
            editors = dom.visible(self.page, dom.EDITOR)
            if peer and editors.count() == 1 and editors.is_editable():
                return peer, editors.element_handle(timeout=2000)
            self.page.wait_for_timeout(250)
        raise ValueError("Không xác thực được người nhận hoặc ô nhập. Kiểm tra HEADER, USER, EDITOR.")

    def outgoing_count(self):
        legacy = dom.visible(self.page, dom.OUTGOING).filter(has_text=re.compile(r"^\s*Hi\s*$")).count()
        return max(legacy, len(dom.outgoing_hi(self.page)))

    def confirmation(self, token, peer, editor, before):
        until = time.monotonic() + 8
        while time.monotonic() < until:
            self.page.wait_for_timeout(400)
            self.verify(token, peer)
            if dom.visible(self.page, dom.FAILED).count():
                return "failed"
            if editor.evaluate(EMPTY_TEXT) and self.outgoing_count() > before:
                self.page.wait_for_timeout(800)
                self.verify(token, peer)
                if dom.visible(self.page, dom.FAILED).count():
                    return "failed"
                if self.outgoing_count() > before:
                    return "observed"
        return "uncertain"

    def process(self, token):
        if token.startswith("@"):
            status = history.status(self.db, history.today(), token)
            if status:
                LOG.info("%s • Đã có lượt hôm nay (%s), bỏ qua.", token, status)
                return
        peer, editor = self.open_chat(token)
        day = history.today()
        recipient = self.history_key(peer)
        previous = history.status(self.db, day, recipient)
        if previous:
            LOG.info("%s • Đã có lượt hôm nay (%s), bỏ qua.", peer, previous)
            return
        if not editor.evaluate(EMPTY_TEXT):
            raise ValueError(f"{peer} • Có bản nháp, giữ nguyên.")
        self.eligible += 1
        if not self.send:
            LOG.info("QUÉT THỬ • %s khớp tiêu đề chat, ô nhập sẵn sàng. Không gửi.", peer)
            return
        if self.attempted:
            delay = random.uniform(5, 15)
            LOG.info("Chờ %.1f giây trước người tiếp theo.", delay)
            self.page.wait_for_timeout(int(delay * 1000))
        self.verify(token, peer)
        now = datetime.now()
        if day != history.today() or (now.hour, now.minute, now.second) >= (23, 59, 40):
            raise dom.Halt("Sắp đổi ngày hoặc đã qua ngày. Chờ lượt chạy mới.")
        if not editor.evaluate(EMPTY_TEXT):
            raise ValueError(f"{peer} • Phát hiện bản nháp sau khi chờ.")
        if dom.visible(self.page, dom.FAILED).count():
            raise ValueError(f"{peer} • Có lỗi gửi cũ trong cửa sổ chat, cần kiểm tra.")
        stamps = dom.outgoing_hi(self.page)
        if dom.hi_today(stamps, now):
            if history.reserve(self.db, day, recipient):
                history.finish(self.db, day, recipient, "already_visible")
            LOG.info("%s • Đã có Hi gửi đi hôm nay trên TikTok, bỏ qua.", peer)
            return
        before = self.outgoing_count()
        self.verify(token, peer)
        if not history.reserve(self.db, day, recipient):
            LOG.info("%s • Đã có lượt khác giữ chỗ.", peer)
            return
        self.attempted = True
        LOG.info("%s • Đã giữ lượt %s, chuẩn bị gửi Hi.", peer, day)
        try:
            editor.fill(TEXT, timeout=3000)
            self.page.wait_for_timeout(200)
            self.verify(token, peer)
            if history.today() != day or editor.evaluate(READ_TEXT) != TEXT:
                raise dom.Halt("Ngày hoặc nội dung ô soạn đã thay đổi. Kiểm tra bản nháp.")
            if (ROOT / ".paused").exists():
                raise dom.Halt("Đã tắt lịch. Kiểm tra bản nháp trong cuộc trò chuyện.")
            editor.press("Enter", timeout=3000)
            result = self.confirmation(token, peer, editor, before)
        except Exception:
            history.finish(self.db, day, recipient, "uncertain")
            LOG.warning("%s • Chưa xác nhận. Không tự gửi lại hôm nay.", peer)
            raise
        history.finish(self.db, day, recipient, result)
        if result == "observed":
            self.confirmed += 1
            LOG.info("%s • Đã thấy tin Hi mới gửi đi trên giao diện.", peer)
        else:
            self.errors += 1
            LOG.warning("%s • %s. Kiểm tra thủ công, không gửi lại hôm nay.", peer,
                        "TikTok báo gửi lỗi" if result == "failed" else "Chưa xác nhận được tin đi")

    def scan(self):
        self.wait_ready()
        if not self.rows.count():
            LOG.info("Hộp thư trống.")
            return 0
        self.rows.first.evaluate(dom.SCROLL, True)
        self.page.wait_for_timeout(350)
        seen, skipped, inspected, badges = set(), set(), set(), set()
        stagnant = 0
        found_badge = False
        # Xét lại DOM sau từng lần mở chat vì TikTok có thể đưa dòng vừa gửi lên đầu.
        for _ in range(2000):
            self.check()
            rows = dom.inspect_nodes(self.rows)
            if not rows:
                raise dom.Halt("Danh sách chat biến mất. Kiểm tra lại bằng --login.")
            candidate = None
            for index, row in enumerate(rows):
                identity = row["conv"] or key(row)
                if identity:
                    inspected.add(identity)
                if not row["streak"]:
                    continue
                if identity:
                    badges.add(identity)
                found_badge = True
                token = key(row)
                if row["group"] or not token:
                    marker = (index, row["peer"], row["group"])
                    if marker not in skipped:
                        skipped.add(marker)
                        if row["group"]:
                            LOG.info("Bỏ qua dòng %d có dấu hiệu chat nhóm.", index+1)
                        else:
                            self.errors += 1
                            LOG.warning("Dòng %d có chuỗi nhưng thiếu định danh. Kiểm tra USER, AVATAR.", index+1)
                    continue
                if token not in seen:
                    candidate = token
                    break
            if candidate:
                seen.add(candidate)
                stagnant = 0
                label = candidate if candidate.startswith("@") else "Dòng có ảnh đại diện"
                try:
                    self.process(candidate)
                except (ValueError, BrowserError) as exc:
                    self.check()
                    self.errors += 1
                    LOG.warning("%s • Bỏ qua. %s", label, str(exc).splitlines()[0][:220])
                continue
            moved = self.rows.first.evaluate(dom.SCROLL, False)
            stagnant = 0 if moved else stagnant + 1
            if stagnant >= 3:
                break
            self.page.wait_for_timeout(650 if moved else 1100)
        else:
            raise dom.Halt("Đã tới giới hạn quét. Kiểm tra vùng cuộn trong dom.py.")
        LOG.info("Đã kiểm tra %d cuộc trò chuyện có định danh, %d cuộc có huy hiệu chuỗi.",
                 len(inspected), len(badges))
        if not found_badge:
            LOG.warning("Không xác định được chuỗi trên TikTok Web. Không thấy huy hiệu không có nghĩa là không có chuỗi. Bỏ qua gửi.")
        LOG.info("Kết quả • đủ điều kiện %d | thấy gửi đi %d | lỗi hoặc chưa rõ %d",
                 self.eligible, self.confirmed, self.errors)
        return 1 if self.errors else 0


class ListedInbox(Inbox):
    """Chỉ nhận các cá nhân và nhóm được chỉ định trong friends.txt."""

    def __init__(self, page, db, send, targets, lookup):
        super().__init__(page, db, send)
        self.targets = tuple(targets)
        self.lookup = lookup
        self.matches = {}
        self.group_titles = {}

    def history_key(self, peer):
        if peer.startswith("group:"):
            return "group-id:" + self.matches[peer]
        return peer

    def identity(self, token, row):
        if token.startswith("group:"):
            return token if dom.group_is_open(self.page, row) else ""
        return super().identity(token, row)

    @staticmethod
    def row_id(row):
        return row["conv"] or row["peer"]

    def collect_rows(self, stop_at=None):
        self.rows.first.evaluate(dom.SCROLL, True)
        self.page.wait_for_timeout(400)
        result = {}
        still = 0
        for _ in range(500):
            self.check()
            for row in dom.inspect_nodes(self.rows):
                identity = self.row_id(row)
                if identity:
                    result[identity] = row
            if stop_at in result:
                return result
            moved = self.rows.first.evaluate(dom.SCROLL, False)
            still = 0 if moved else still + 1
            if still >= 3:
                return result
            self.page.wait_for_timeout(550 if moved else 1100)
        raise dom.Halt("Chưa quét hết danh sách. Kiểm tra vùng cuộn của hộp thư.")

    def find(self, token):
        if token not in self.targets or token not in self.matches:
            raise dom.Halt("Tài khoản nằm ngoài danh sách đã chọn.")
        rows = [(i, r) for i, r in enumerate(dom.inspect_nodes(self.rows))
                if self.row_id(r) == self.matches[token]]
        if token.startswith("group:"):
            rows = [(i, r) for i, r in rows if not r["peer"] and r["conv"]
                    and r["nickname"] == self.group_titles[token]]
        else:
            rows = [(i, r) for i, r in rows if not r["group"] and r["peer"] in ("", token)]
        if len(rows) != 1:
            raise ValueError("Không xác định duy nhất được dòng chat đã chọn.")
        return rows[0]

    def open_chat(self, token):
        try:
            self.find(token)
        except ValueError:
            self.collect_rows(stop_at=self.matches[token])
        peer, editor = super().open_chat(token)
        if peer != token:
            raise ValueError("Tiêu đề chat khác @username đã chọn. Không gửi.")
        self.verify(token, peer)
        _, row = self.find(token)
        if row["conv"]:
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO verified_chats VALUES (?, ?)", (peer, row["conv"]))
        return peer, editor

    def verify(self, token, peer):
        if peer != token or token not in self.targets:
            raise dom.Halt("Tài khoản không khớp với friends.txt.")
        super().verify(token, peer)

    def scan(self):
        self.wait_ready()
        if not self.rows.count():
            raise dom.Halt("Hộp thư đang trống. Không có người nhận khớp danh sách.")
        rows = self.collect_rows()
        LOG.info("Đã đọc %d dòng chat có định danh. Danh sách yêu cầu %d cuộc trò chuyện.", len(rows), len(self.targets))
        cache = dict(self.db.execute("SELECT peer, conv FROM verified_chats"))
        processed_groups = set()
        for peer in self.targets:
            self.check()
            try:
                cached = cache.get(peer)
                if peer.startswith("group:"):
                    conv = contacts.resolve_group(peer, rows, cached)
                    if conv in processed_groups:
                        LOG.info("%s • Đã kiểm tra cùng ID nhóm, bỏ qua.", peer)
                        continue
                    self.matches[peer] = conv
                    self.group_titles[peer] = rows[conv]["nickname"]
                    self.process(peer)
                    processed_groups.add(conv)
                    continue
                hint = ("", "")
                if cached not in rows and not any(r["peer"] == peer for r in rows.values()):
                    hint = self.lookup(peer)
                self.matches[peer] = contacts.resolve(peer, rows, cached, hint)
                self.process(peer)
            except (ValueError, BrowserError) as exc:
                self.check()
                self.errors += 1
                LOG.warning("%s • %s", peer, str(exc).splitlines()[0][:220])
        LOG.info("Kết quả • đủ điều kiện %d/%d | thấy gửi đi %d | lỗi hoặc chưa rõ %d",
                 self.eligible, len(self.targets), self.confirmed, self.errors)
        return 1 if self.errors else 0


def run(args):
    if args.send and (ROOT / ".paused").exists():
        raise dom.Halt("Lịch đang tắt. Bật lại trong menu TikTok Streak trước khi gửi.")
    if not args.login and not PROFILE.is_dir():
        raise dom.Halt("Chưa có hồ sơ TikTok. Hãy chạy --login trước.")
    targets = () if args.login else contacts.read_list(ROOT / "friends.txt")
    if args.send:
        now = datetime.now()
        if now.hour == 0 and now.minute < 5:
            LOG.info("Chưa tới 00:05, chờ lượt hằng ngày.")
            return 0
        with history.open_history(ROOT / "state.sqlite3") as db:
            waiting = history.remaining(db, history.today(), targets)
        LOG.info("Còn %d/%d cuộc trò chuyện chưa có lượt hôm nay.", len(waiting), len(targets))
        if not waiting:
            return 0
        targets = waiting
    with sync_playwright() as pw:
        channel = "chrome" if (ROOT / ".use-chrome").is_file() else None
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE), channel=channel, headless=not (args.login or args.headed),
            viewport={"width": 1440, "height": 900}, accept_downloads=False)
        public = None
        def public_hint(peer):
            nonlocal public
            if public is None:
                public = pw.chromium.launch(channel=channel, headless=True)
            tab = public.new_page()
            try:
                return contacts.lookup(tab, peer)
            finally:
                tab.close()

        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.set_default_timeout(5000)
            with history.open_history(ROOT / "state.sqlite3") as db:
                inbox = ListedInbox(page, db, args.send, targets, public_hint)
                if args.login:
                    page.goto("https://www.tiktok.com/login/qrcode?lang=vi-VN", wait_until="domcontentloaded", timeout=60000)
                    input("Đăng nhập và xác minh trong Chromium. Giữ cửa sổ mở, quay lại đây nhấn Enter... ")
                try:
                    page.goto(dom.INBOX, wait_until="domcontentloaded", timeout=60000)
                except BrowserError:
                    inbox.check()
                    raise
                if args.login:
                    input("Kiểm tra hộp thư, hoàn tất xác minh nếu có. Nhấn Enter tại đây để lưu và đóng... ")
                    inbox.wait_ready(timeout=8)
                    LOG.info("Đã mở được hộp thư. Hồ sơ nằm trong tiktok_profile.")
                    return 0
                return inbox.scan()
        finally:
            if public:
                public.close()
            context.close()


def main():
    parser = argparse.ArgumentParser(description="Giữ chuỗi TikTok. Mặc định chỉ quét thử.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--login", action="store_true", help="Đăng nhập thủ công và lưu phiên")
    mode.add_argument("--dry-run", action="store_true", help="Mở chat để đối chiếu, không nhập hoặc gửi")
    mode.add_argument("--send", action="store_true", help="Gửi Hi cho các cá nhân và nhóm đã xác minh trong friends.txt")
    parser.add_argument("--headed", action="store_true", help="Hiện Chromium để kiểm tra giao diện")
    args = parser.parse_args()
    setup_logging()
    LOG.info("Bắt đầu • %s", "đăng nhập" if args.login else "gửi" if args.send else "quét thử")
    try:
        with single_instance():
            return run(args)
    except dom.Halt as exc:
        LOG.warning("Dừng an toàn • %s", exc)
        return 2
    except KeyboardInterrupt:
        LOG.warning("Đã dừng theo yêu cầu.")
        return 130
    except Exception as exc:
        LOG.error("%s • %s", type(exc).__name__, str(exc).splitlines()[0][:400] if str(exc) else "Lỗi chưa rõ")
        return 1
    finally:
        LOG.info("Kết thúc lượt chạy.")


if __name__ == "__main__":
    raise SystemExit(main())
