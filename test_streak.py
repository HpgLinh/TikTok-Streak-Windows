"""Kiểm thử ngoại tuyến. Playwright chặn mọi request, không dùng hồ sơ của bạn."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

import dom
import history
import contacts
from main import Inbox, ListedInbox


HTML = """
<!doctype html><meta charset="utf-8">
<style>article{height:42px} #editor{height:40px;border:solid 1px}</style>
<main>
 <article data-e2e="chat-list-item" data-username="An">An <b data-e2e="streak-badge">12</b></article>
 <article data-e2e="chat-list-item" data-username="binh">Bình 🔥
   <span data-e2e="message-preview"><img alt="streak"></span></article>
 <article data-e2e="chat-list-item" data-username="chi" data-chat-type="group">Nhóm
   <b data-e2e="streak-badge">2</b></article>
 <article data-e2e="chat-list-item" data-username="dao">Đào
   <b data-e2e="streak-badge" aria-label="Restore streak">6</b></article>
 <article data-e2e="chat-list-item" data-username="duc">Đức
   <b data-e2e="streak-badge" hidden>9</b></article>
</main>
<header data-e2e="chat-header">Chat</header>
<div id="messages"></div>
<div data-e2e="message-input-area"><div id="editor" contenteditable="true"></div></div>
<script>
const head = document.querySelector('header'), list=document.querySelector('main');
window.sent = [];
list.onclick = ev => {
  const row = ev.target.closest('article');
  head.innerHTML = '<a href="/@'+row.dataset.username+'">User</a>';
  window.opened = row;
};
editor.onkeydown = ev => {
  if(ev.key!=='Enter') return;
  ev.preventDefault();
  sent.push([opened.dataset.username,editor.innerText]);
  if(!window.noReceipt) messages.insertAdjacentHTML('beforeend',
      '<p data-e2e="outgoing-message">'+editor.innerText+'</p>');
  editor.innerText = '';
  list.prepend(opened);
};
</script>"""


class HistoryTests(unittest.TestCase):
    def test_example_list_has_no_active_recipients(self):
        sample = Path(__file__).with_name("friends.example.txt")
        with self.assertRaises(dom.Halt):
            contacts.read_list(sample)
        self.assertTrue(all(not line.strip() or line.strip().startswith("#")
                            for line in sample.read_text(encoding="utf-8").splitlines()))

    def test_resume_only_never_attempted_today(self):
        with history.open_history(":memory:") as db:
            targets=("@a","@b","@c","group:study","group:book club","group:team?")
            db.executemany("INSERT INTO verified_chats VALUES (?,?)",
                           [("group:study","10"),("group:book club","20"),("group:team?","30")])
            for peer in ("@a","@b","@c","group-id:10"):
                history.reserve(db,"2025-04-12",peer)
            for key,outcome in zip(targets[:3],["observed","uncertain","failed"]):
                history.finish(db,"2025-04-12",key,outcome)
            self.assertEqual(history.remaining(db,"2025-04-12",targets),targets[-2:])
            for key in ("group-id:20","group-id:30"):
                history.reserve(db,"2025-04-12",key)
            self.assertFalse(history.remaining(db,"2025-04-12",targets))
            self.assertEqual(history.remaining(db,"2025-04-13",targets),targets)
    def test_list_parsing_and_safe_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder) / "friends.txt"
            for data in [None, "# comment", "@an\ninvalid", "group:  "]:
                if data is not None:
                    f.write_text(data, encoding="utf-8")
                with self.assertRaises(dom.Halt):
                    contacts.read_list(f)
            f.write_text("\ufeff# Cá nhân\n@Mai\n@mai\n@an.1", encoding="utf-8")
            self.assertEqual(contacts.read_list(f), ("@mai", "@an.1"))
            f.write_text("@an\ngroup: book club\ngroup:book club\ngroup: Team?", encoding="utf-8")
            self.assertEqual(contacts.read_list(f), ("@an", "group:book club", "group:team?"))

    def test_group_id_and_ambiguity(self):
        one = dict(conv="10", nickname="Team?", peer="")
        two = dict(conv="20", nickname="Team?", peer="")
        with self.assertRaises(ValueError):
            contacts.resolve_group("group:team?", {"10": one, "20": two}, None)
        with self.assertRaises(ValueError):
            contacts.resolve_group("group:team?", {"20": two}, "10")
        self.assertEqual(contacts.resolve_group("group:team?", {"10": one}, None), "10")
        with self.assertRaises(ValueError):
            contacts.resolve_group("group:team?", {"10": dict(one, peer="@an")}, None)
        with self.assertRaises(ValueError):
            contacts.resolve_group("group:team?", {"10": dict(one, nickname="x")}, None)

    def test_ambiguous_nickname(self):
        row = dict(group=False, nickname="Mai", peer="", avatar="")
        with self.assertRaises(ValueError):
            contacts.resolve("@mai", {"1": row, "2": row}, None, ("mai", ""))

    def test_restart_reservation_and_next_day(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"db"
            with history.open_history(path) as db:
                self.assertTrue(history.reserve(db, "2025-04-10", "@an"))
            with history.open_history(path) as db:
                self.assertFalse(history.reserve(db, "2025-04-10", "@an"))
                self.assertTrue(history.reserve(db, "2025-04-11", "@an"))
                self.assertTrue(history.reserve(db, "2025-04-11", "@binh"))


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = self.enterContext(history.open_history(Path(folder.name)/"history.db"))
        self.page = self.browser.new_page(service_workers="block")
        self.addCleanup(self.page.close)
        self.page.route("**/*", lambda r: r.fulfill(status=200, content_type="text/html; charset=utf-8",
                                                    body=HTML) if r.request.url == dom.INBOX else r.abort())
        self.page.goto(dom.INBOX)
        self.bot = Inbox(self.page, self.db, True)
        # Giữ thao tác DOM thật, rút ngắn thời gian chờ giữa các vòng quét ở test.
        real_wait = self.page.wait_for_timeout
        self.enterContext(patch.object(self.page, "wait_for_timeout", lambda ms: real_wait(min(ms, 20))))

    def test_filter_dry_run_and_restart(self):
        self.bot.send = False
        self.assertEqual(self.bot.scan(), 0)
        self.assertEqual(self.bot.eligible, 1)
        self.assertEqual(self.page.evaluate("sent"), [])
        self.assertIsNone(history.status(self.db, history.today(), "@an"))
        self.bot.send = True
        self.assertEqual(self.bot.scan(), 0)
        self.assertEqual(history.status(self.db, history.today(), "@an"), "observed")
        self.assertEqual(Inbox(self.page, self.db, True).scan(), 0)
        self.assertEqual(self.page.evaluate("sent"), [["An", "Hi"]])

    def test_tray_pause_during_batch(self):
        with tempfile.TemporaryDirectory() as temp, patch("main.ROOT", Path(temp)):
            (Path(temp)/".paused").touch()
            with self.assertRaisesRegex(dom.Halt, "tắt lịch"):
                self.bot.scan()
            self.assertEqual(self.page.evaluate("sent"), [])
            self.bot.send = False
            self.assertEqual(self.bot.scan(), 0)
            self.assertEqual(self.page.evaluate("sent"), [])

    def test_only_listed_even_without_badge(self):
        self.page.evaluate("list.children[1].setAttribute('data-conv-id','chat2')")
        def unexpected(peer):
            self.fail("Không cần đọc hồ sơ công khai khi đã biết người nhận")
        def bot(send):
            return ListedInbox(self.page, self.db, send, ("@binh",), unexpected)
        self.assertEqual(bot(False).scan(), 0)
        self.assertEqual(self.page.evaluate("sent"), [])
        self.assertEqual(self.db.execute("SELECT * FROM verified_chats").fetchall(), [("@binh","chat2")])
        self.assertEqual(bot(True).scan(), 0)
        self.assertEqual(bot(True).scan(), 0)
        self.assertEqual(self.page.evaluate("sent"), [["binh","Hi"]])

    def test_cache_never_overrides_header(self):
        self.page.evaluate("""() => {
            list.firstElementChild.dataset.convId = 'old';
            list.onclick = () => head.innerHTML = '<a href="/@someone">Other</a>';
        }""")
        self.db.execute("INSERT INTO verified_chats VALUES ('@an','old')")
        bot = ListedInbox(self.page, self.db, True, ("@an",), None)
        with patch.object(dom, "current_peer", return_value="@someone"):
            self.assertEqual(bot.scan(), 1)
        self.assertEqual(self.page.evaluate("sent"), [])
        self.assertIsNone(history.status(self.db, history.today(), "@someone"))

    def test_list_rejects_outsider(self):
        bot = ListedInbox(self.page, self.db, True, ("@unknown",), lambda _: ("", ""))
        self.assertEqual(bot.scan(), 1)
        self.assertEqual(self.page.evaluate("sent"), [])
        self.assertEqual(self.page.evaluate("typeof opened"), "undefined")

    def group_fixture(self):
        self.page.evaluate("""() => {
            list.innerHTML = '<article data-e2e="dm-new-conversation-item" data-conv-id="77">' +
                '<p data-e2e="dm-new-conversation-nickname">Team?</p></article>';
            list.onclick = e => {
                window.opened = e.target.closest('article');
                opened.setAttribute('aria-selected','true');
                head.innerHTML = '<p data-e2e="dm-new-chat-nickname"></p><p class="PGroupSize">3 members</p>';
                head.firstElementChild.innerText = opened.firstElementChild.innerText;
            };
        }""")

    def test_group_dry_run_and_rename_keep_one_daily_send(self):
        self.group_fixture()
        def run(send, targets=("group:team?",)):
            return ListedInbox(self.page, self.db, send, targets, None).scan()
        self.assertEqual(run(False), 0)
        self.assertEqual(self.page.evaluate("sent"), [])
        self.assertEqual(self.db.execute("SELECT * FROM verified_chats").fetchall(), [("group:team?", "77")])
        self.assertEqual(run(True), 0)
        self.assertEqual(history.status(self.db, history.today(), "group-id:77"), "observed")
        self.page.evaluate("list.querySelector('p').innerText='New name'")
        self.assertEqual(run(True, ("group:team?", "group:new name")), 0)
        self.assertEqual(run(True, ("group:new name",)), 0)
        self.assertEqual(self.page.evaluate("sent.map(x=>x[1])"), ["Hi"])

    def test_group_requires_member_count_selection_and_title(self):
        self.group_fixture()
        self.page.locator('article').click()
        row, = dom.inspect_nodes(self.bot.rows)
        self.assertTrue(dom.group_is_open(self.page, row))
        self.assertFalse(dom.group_is_open(self.page, dict(row, selected=False)))
        self.assertFalse(dom.group_is_open(self.page, dict(row, nickname="Another")))
        self.page.evaluate("head.querySelector('.PGroupSize').remove()")
        self.assertFalse(dom.group_is_open(self.page, row))

    def test_group_switch_before_enter_stops(self):
        self.group_fixture()
        self.page.evaluate("""() => editor.oninput = () => head.firstElementChild.innerText='Other'""")
        bot = ListedInbox(self.page, self.db, True, ("group:team?",), None)
        with self.assertRaises(dom.Halt):
            bot.scan()
        self.assertEqual(self.page.evaluate("sent"), [])
        self.assertEqual(history.status(self.db, history.today(), "group-id:77"), "uncertain")

    def test_already_sent_manually(self):
        self.group_fixture()
        self.page.evaluate("""() => messages.innerHTML =
          '<section data-e2e="dm-new-message-list"><p data-e2e="dm-new-time-separator">02:49</p>'+
          '<div data-e2e="dm-new-chat-item"><div data-area="msg" style="display:flex;flex-direction:row-reverse">'+
          '<p data-e2e="dm-new-message-text">Hi</p></div></div></section>'""")
        self.assertEqual(dom.outgoing_hi(self.page),["02:49"])
        self.page.evaluate("document.querySelector('[data-area]').style.flexDirection='row'")
        self.assertEqual(dom.outgoing_hi(self.page),[])
        self.page.evaluate("document.querySelector('[data-area]').style.flexDirection='row-reverse'")
        bot=ListedInbox(self.page,self.db,True,("group:team?",),None)
        self.assertEqual(bot.scan(),0)
        self.assertEqual(self.page.evaluate("sent"),[])
        self.assertEqual(history.status(self.db,history.today(),"group-id:77"),"already_visible")

    def test_group_without_descriptive_css_classes(self):
        self.group_fixture()
        self.page.locator('article').click()
        row, = dom.inspect_nodes(self.bot.rows)
        self.page.evaluate("""() => {
            head.outerHTML = '<section data-e2e="dm-new-chatbox"><div class="css-a1">' +
              '<div role="columnheader"><span data-e2e="top-chat-avatar">A</span>' +
              '<div><p data-e2e="dm-new-chat-nickname">Team?</p><p id="size">3 members</p></div>' +
              '</div></div></section>';
        }""")
        self.assertTrue(dom.group_is_open(self.page, row))
        self.page.evaluate("document.querySelector('#size').innerText='4 thành viên'")
        self.assertTrue(dom.group_is_open(self.page, row))
        self.page.evaluate("document.querySelector('#size').innerText='@user123'")
        self.assertFalse(dom.group_is_open(self.page, row))
        self.page.evaluate("document.querySelector('#size').innerText='3 members'; document.querySelector('#size').setAttribute('data-e2e','chat-uniqueid')")
        self.assertFalse(dom.group_is_open(self.page, row))

    def test_reorder_and_delay(self):
        self.page.evaluate("""() => {
            const row = list.firstElementChild.cloneNode(true);
            row.dataset.username = 'Mai'; list.append(row);
        }""")
        with patch("main.random.uniform", return_value=7) as delay:
            self.assertEqual(self.bot.scan(), 0)
            delay.assert_called_once_with(5, 15)
        self.assertEqual(self.page.evaluate("sent"), [["An", "Hi"], ["Mai", "Hi"]])

    def test_draft_preserved(self):
        self.page.evaluate("editor.innerText='Bản nháp'")
        self.assertEqual(self.bot.scan(), 1)
        self.assertEqual(self.page.evaluate("editor.innerText"), "Bản nháp")
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_new_inbox_unread_is_not_a_streak(self):
        self.page.evaluate("""() => {
          document.body.innerHTML = '<article data-e2e="dm-new-conversation-item" data-conv-id="c1" aria-selected="true" data-username="mai">' +
            '<span class="DivAvatarBadge"><span>2</span></span>' +
            '<span data-e2e="dm-new-conversation-unread">2</span>' +
            '<p class="SpanInfoExtract">🔥 42 <img alt="streak"></p></article>' +
            '<div data-e2e="dm-new-chatbox"><div class="DivChatHeader"><div class="DivChatHeaderContentWrapper">' +
            '<a href="/@mai"><p data-e2e="chat-uniqueid">@mai</p></a></div></div></div>';
        }""")
        row, = dom.inspect_nodes(self.bot.rows)
        self.assertEqual(row["conv"], "c1")
        self.assertFalse(row["streak"])
        self.assertEqual(dom.current_peer(self.page, row), "@mai")
        self.assertEqual(self.bot.scan(), 0)
        self.assertEqual(self.bot.eligible, 0)
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_stop_login_captcha_and_limit(self):
        for html in ['<div id="captcha_container">Puzzle</div>',
                     '<div data-e2e="login-modal">Login</div>', '<h2>Xác minh để tiếp tục</h2>']:
            self.page.goto(dom.INBOX)
            self.page.evaluate("s => document.body.insertAdjacentHTML('beforeend', s)", html)
            with self.assertRaisesRegex(dom.Halt, "login"):
                self.bot.scan()
        self.page.goto(dom.INBOX)
        self.bot.limited = True
        with self.assertRaisesRegex(dom.Halt, "429"):
            self.bot.scan()
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_captcha_after_fill(self):
        self.page.evaluate("""() => editor.oninput = () => {
           document.body.insertAdjacentHTML('beforeend','<div id="captcha_container">Puzzle</div>');
        }""")
        with self.assertRaisesRegex(dom.Halt, "login"):
            self.bot.scan()
        self.assertEqual(self.page.evaluate("sent"), [])
        self.assertEqual(history.status(self.db, history.today(), "@an"), "uncertain")

    def test_receiver_changed_after_fill(self):
        self.page.evaluate("""() => editor.oninput = () => head.innerHTML = '<a href="/@bob">Bob</a>'""")
        with self.assertRaisesRegex(dom.Halt, "Người nhận"):
            self.bot.scan()
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_unconfirmed_not_repeated(self):
        self.page.evaluate("window.noReceipt = true")
        self.assertEqual(self.bot.scan(), 1)
        self.assertEqual(history.status(self.db, history.today(), "@an"), "uncertain")
        self.assertEqual(Inbox(self.page, self.db, True).scan(), 0)
        self.assertEqual(self.page.evaluate("sent"), [["An", "Hi"]])

    def test_redirect(self):
        self.page.evaluate("history.replaceState(null,'','/login?redirect=messages')")
        with self.assertRaisesRegex(dom.Halt, "login"):
            self.bot.scan()

    def test_load_more_on_scroll(self):
        self.page.evaluate("""() => {
            list.style.cssText = 'height:100px;overflow-y:auto';
            list.addEventListener('scroll', () => {
                const row = list.firstElementChild.cloneNode(true);
                row.dataset.username = 'Linh';
                list.append(row);
            }, {once:true});
        }""")
        self.bot.send = False
        self.assertEqual(self.bot.scan(), 0)
        self.assertEqual(self.bot.eligible, 2)
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_send_failed(self):
        self.page.evaluate("""() => editor.addEventListener('keydown', () => {
            messages.insertAdjacentHTML('beforeend','<p data-e2e="send-failed">Error</p>');
        })""")
        self.assertEqual(self.bot.scan(), 1)
        self.assertEqual(history.status(self.db, history.today(), "@an"), "failed")
        self.assertEqual(Inbox(self.page, self.db, True).scan(), 0)
        self.assertEqual(self.page.evaluate("sent"), [["An", "Hi"]])

    def test_local_profile_reopened(self):
        with tempfile.TemporaryDirectory() as folder:
            for first in (True, False):
                context = self.pw.chromium.launch_persistent_context(
                    user_data_dir=folder, headless=True, service_workers="block")
                try:
                    context.route("**/*", lambda r: r.fulfill(status=200, body="<p>Test</p>",
                                                              content_type="text/html"))
                    tab = context.pages[0]
                    tab.goto("https://example.invalid/")
                    if first:
                        tab.evaluate("localStorage.setItem('test', '1')")
                        tab.evaluate("document.cookie='mock=1; Max-Age=1800; Secure'")
                    else:
                        self.assertEqual(tab.evaluate("localStorage.getItem('test')"), "1")
                        self.assertEqual(tab.evaluate("document.cookie"), "mock=1")
                finally:
                    context.close()


if __name__ == "__main__":
    unittest.main()
