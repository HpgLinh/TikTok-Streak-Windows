"""Tất cả selector CSS phụ thuộc vào TikTok Web nằm ở đây.

Dùng F12 khi chạy --login để kiểm tra selector trên chính tài khoản của bạn.
Chỉ trỏ ROW vào một dòng, HEADER vào phần đầu cuộc chat đang mở.
"""
import re
from urllib.parse import urlsplit

INBOX = "https://www.tiktok.com/messages"
PROFILE_TITLE = '[data-e2e="user-title"]'
PROFILE_SUBTITLE = '[data-e2e="user-subtitle"]'
PROFILE_PHOTO = '[data-e2e="user-avatar"] img, img[data-e2e="user-avatar"]'
NICKNAME = '[data-e2e="dm-new-conversation-nickname"]'
GROUP_TITLE = '[data-e2e="dm-new-chat-nickname"], [data-e2e="group-chat-name"]'
GROUP_SIZE = ('[class*="PGroupSize"], [data-e2e="group-members"], '
              '[data-e2e="dm-new-chat-nickname"] + p:not([data-e2e="chat-uniqueid"])')
ROW = ('[data-e2e="dm-new-conversation-item"], [data-e2e="chat-list-item"], '
       '[data-e2e="conversation-item"]')
# Một số bản TikTok chỉ có mã CSS ngẫu nhiên. Giới hạn tìm kiếm ở
# phần con trực tiếp chứa cả ảnh và tiêu đề của khung hội thoại.
HEADER = ('[data-e2e="dm-new-chatbox"] > div:has([data-e2e="top-chat-avatar"])'
          ':has([data-e2e="dm-new-chat-nickname"]), '
          '[data-e2e="chat-header"], [data-e2e="message-header"], '
          '[data-e2e="chat-room-header"], [class*="DivChatHeader"]:not([class*="DivChatHeaderContent"]), '
          '[class*="DivChatRoomHeader"]')
EDITOR = ('[data-e2e="message-input-area"] [contenteditable="true"], '
          '[data-e2e="message-input"][contenteditable="true"], '
          '[data-e2e="message-input"] [contenteditable="true"], '
          'textarea[data-e2e="message-input"], '
          '[class*="DivInputArea"] .public-DraftEditor-content[contenteditable="true"]')
# Chỉ chọn bong bóng tin CỦA BẠN. Nếu không thấy, giữ trạng thái chưa xác nhận.
OUTGOING = ('[data-e2e="chat-item"][data-is-self="true"], '
            '[data-e2e="message-item"][data-is-self="true"], '
            '[data-e2e="outgoing-message"], [data-e2e="chat-item"] [data-owner="self"]')
FAILED = '[data-e2e="send-failed"], [data-e2e="message-send-error"]'
EMPTY = '[data-e2e="chat-list-empty"], [data-e2e="empty-chat-list"]'

# Tránh selector chung như svg, nội dung tin nhắn hoặc emoji trong biệt danh.
BADGE = ('[data-e2e="streak-badge"], [data-e2e="chat-streak"], '
         '[data-e2e="streak-icon"], [class*="StreakBadge"], [class*="StreakIcon"], '
         'img[alt*="streak" i], img[alt*="chuỗi" i], '
         'svg[aria-label*="streak" i], svg[aria-label*="chuỗi" i], '
         '[role="img"][aria-label*="streak" i], [role="img"][aria-label*="chuỗi" i]')
EXPIRED = ('[data-streak-status="expired"], [data-streak-status="ended"], '
           '[data-e2e="streak-restore"], [data-e2e="streak-ended"]')
GROUP = ('[data-chat-type="group"], [data-is-group="true"], [class*="PGroupSize"], '
         '[data-e2e="group-avatar"], [data-e2e="group-chat-icon"], [data-e2e="group-members"]')
USER = ('a[href*="/@"], [data-username], [data-e2e="chat-username"], [data-e2e="chat-uniqueid"], '
        '[data-e2e="message-username"], [class*="PUsername"]')
AVATAR = ('[data-e2e="dm-new-conversation-avatar"] img, [data-e2e="top-chat-avatar"] img, '
          '[data-e2e="avatar"] img, img[data-e2e="avatar"], img[class*="Avatar"]')
PREVIEW = ('[data-e2e="chat-last-message"], [data-e2e="message-preview"], [class*="LastMessage"], '
           '[class*="SpanInfoExtract"], [data-e2e="dm-new-conversation-unread"], [class*="DivAvatarBadge"]')
CHALLENGE = ('#captcha_container, #captcha-verify-container, .captcha_verify_container, '
             'iframe[src*="captcha" i], iframe[src*="/challenge" i], '
             '[data-e2e="captcha"], [data-e2e="verify-dialog"], [id*="secsdk-captcha"]')
LOGIN = ('[data-e2e="login-modal"], [data-e2e="top-login-button"], '
         '[data-e2e="login-button"], iframe[src*="/login"], input[autocomplete="current-password"]')
BLOCK_TEXT = re.compile(
    r"^(?:verify (?:to continue|you are human|your identity)|security verification|"
    r"complete the puzzle|drag the slider|xác minh (?:để tiếp tục|bạn là con người|danh tính)|"
    r"kiểm tra bảo mật|kéo thanh trượt|log in to (?:tiktok|send messages|view messages)|"
    r"đăng nhập (?:vào tiktok|để nhắn tin|để xem tin nhắn))", re.I)
LIMIT_TEXT = re.compile(r"^(too many (requests|attempts)|you're sending messages too fast|"
                        r"quá nhiều (yêu cầu|lần thử)|bạn (đang )?gửi tin nhắn quá nhanh)", re.I)


class Halt(Exception):
    """Dừng cả lượt, kể cả khi đang xử lý một người nhận."""


def visible(page, css):
    return page.locator(css).filter(visible=True)


def outgoing_hi(page):
    """Chỉ xét tin Hi ở phía người gửi trong khung hiện tại, không lưu nội dung chat."""
    lists = visible(page, '[data-e2e="dm-new-message-list"]')
    if lists.count() == 0:
        return []
    if lists.count() != 1:
        raise Halt("Không xác định được duy nhất một khung tin nhắn.")
    return lists.first.evaluate(r"""box => {
      const result = [];
      let stamp = '';
      const nodes = box.querySelectorAll('[data-e2e="dm-new-time-separator"], [data-e2e="dm-new-chat-item"]');
      for (const item of nodes) {
        if (item.dataset.e2e === 'dm-new-time-separator') {
          stamp = item.innerText.trim();
          continue;
        }
        const text = item.querySelector('[data-e2e="dm-new-message-text"]');
        if (!text || !text.getClientRects().length || !/^hi$/i.test(text.innerText.trim())) continue;
        const line = text.closest('[data-area]') || item.querySelector('[data-area]');
        if (!line || getComputedStyle(line).flexDirection !== 'row-reverse') continue;
        const picture = line.querySelector('[data-e2e="chat-avatar"]');
        if (picture && picture.getBoundingClientRect().right < text.getBoundingClientRect().right) continue;
        result.push(stamp);
      }
      return result;
    }""")


def hi_today(stamps, now):
    # Trên TikTok Web, hôm nay chỉ hiện giờ. Ngày khác có thêm ngày, tháng và năm.
    for stamp in stamps:
        stamp = " ".join(stamp.split()).casefold()
        if re.fullmatch(r"(?:(?:today|hôm nay)[, ]+)?\d{1,2}:\d{2}(?:\s*[ap]m)?", stamp):
            return True
        if any(stamp.startswith(prefix) for prefix in (
            now.strftime("%Y-%m-%d"), now.strftime("%d/%m/%Y"), now.strftime("%m/%d/%Y"),
            now.strftime("%B %d, %Y").casefold(), f"{now.day} tháng {now.month}, {now.year}")):
            return True
    return False


def guard(page, limited):
    url = urlsplit(page.url)
    if limited or page.get_by_text(LIMIT_TEXT).filter(visible=True).count():
        raise Halt("TikTok giới hạn tần suất (429). Dừng lượt này, hãy thử lại sau.")
    if (url.hostname not in ("www.tiktok.com", "tiktok.com") or
            re.search(r"/(login|signup|verify|captcha|challenge|passport)(/|$)", url.path, re.I)
            or visible(page, CHALLENGE + ", " + LOGIN).count()
            or page.get_by_text(BLOCK_TEXT).filter(visible=True).count()):
        raise Halt("Phiên hết hạn hoặc cần xác minh/CAPTCHA. Chạy lại --login và tự xác minh.")
    if url.path.rstrip("/") != "/messages":
        raise Halt("Đã rời trang Messages. Kiểm tra phiên bằng --login.")


# Đọc mỗi dòng trong một lần để tránh trộn dữ liệu khi danh sách tự sắp xếp lại.
# Không dùng tên hiển thị làm khóa. Chỉ lấy @username từ vùng định danh.
READ = r"""(nodes, s) => {
  const shown = e => e.getClientRects().length > 0 &&
    getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e).opacity !== '0';
  function read(root) {
    const inside = sel => [root, ...root.querySelectorAll(sel)].filter(e =>
      e.matches(sel) && shown(e) && !e.closest(s.preview));
    function hasStreak() {
      if (inside(s.expired).length) return false;
      return inside(s.badge).some(e => {
        const label = ['aria-label','alt','title','data-streak-status','data-e2e']
          .map(a => e.getAttribute(a) || '').join(' ') + ' ' + e.innerText;
        return !/restore|expired|ended|lost|inactive|khôi phục|đã mất|kết thúc|hết hạn|streak.pet/i.test(label)
          && e.getAttribute('data-streak-count') !== '0';
      });
    }
    const names = new Set();
    for (const e of inside(s.user)) {
      let name = e.getAttribute('data-username');
      if (e.tagName === 'A') {
        const url = new URL(e.href, location.href);
        if (!['www.tiktok.com','tiktok.com'].includes(url.hostname)) continue;
        name = url.pathname.match(/^\/@([\w.]+)\/?$/)?.[1];
      } else if (!name) {
        name = e.innerText.trim().match(/^@([\w.]+)$/)?.[1];
      }
      if (name && /^@?[\w.]{1,32}$/.test(name)) names.add(name.replace(/^@/, '').toLowerCase());
    }
    const imgs = inside(s.avatar);
    const src = imgs.length === 1 ? imgs[0].currentSrc || imgs[0].src : '';
    const avatar = /^https:/.test(src) ? new URL(src).pathname.split('~')[0] : '';
    return {conv:root.getAttribute('data-conv-id') || '',peer: names.size === 1 ? '@'+[...names][0] : '',
      nickname:root.querySelector(s.nickname)?.innerText.trim() || '',
      group: !!inside(s.group).length || names.size > 1 || imgs.length > 1,
      avatar: avatar.length > 20 && !/default|placeholder/i.test(avatar) ? avatar : '',
      streak: hasStreak(), selected: root.matches('[aria-selected="true"],[data-active="true"],[aria-current="true"]')};
  }
  return nodes.map(read);
}"""


def inspect_nodes(nodes):
    return nodes.evaluate_all(READ, dict(badge=BADGE, expired=EXPIRED, group=GROUP,
                                         user=USER, avatar=AVATAR, preview=PREVIEW, nickname=NICKNAME))


def current_peer(page, row):
    heads = inspect_nodes(visible(page, HEADER))
    if len(heads) != 1 or heads[0]["group"] or row["group"]:
        return ""
    head = heads[0]
    if row["peer"]:
        return head["peer"] if head["peer"] == row["peer"] else ""
    # Một số giao diện chỉ có @username ở tiêu đề. Cần cả trạng thái
    # được chọn và ảnh đại diện khớp, không dựa vào tên hiển thị.
    if row["selected"] and row["avatar"] and row["avatar"] == head["avatar"]:
        return head["peer"]
    return ""


def group_is_open(page, row):
    """Yêu cầu dấu hiệu nhóm ở tiêu đề thật, không dựa vào dạng số của ID."""
    if not row["conv"] or not row["selected"] or row["peer"] or not row["nickname"]:
        return False
    headers = visible(page, HEADER)
    if headers.count() != 1:
        return False
    return headers.first.evaluate(r"""(header,s) => {
        const shown = sel => [...header.querySelectorAll(sel)].filter(e =>
          e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
        const titles = shown(s.title), sizes = shown(s.size);
        return titles.length === 1 && sizes.length === 1 &&
          titles[0].innerText.trim().normalize() === s.name.normalize() &&
          /^\d+\s+(?:members?|thành viên)$/iu.test(sizes[0].innerText.trim()) &&
          !shown(s.user).length;
    }""", dict(title=GROUP_TITLE, size=GROUP_SIZE, user=USER, name=row["nickname"]))


# Tìm vùng cuộn gần dòng chat nhất. Không cuộn phần nội dung tin.
SCROLL = """(row, reset) => {
    for (let p = row.parentElement; p; p = p.parentElement) {
        if (p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY)) {
            const before = p.scrollTop;
            p.scrollTop = reset ? 0 : before + Math.max(1, Math.floor(p.clientHeight * .75));
            return p.scrollTop !== before;
        }
    }
    return false;
}"""
