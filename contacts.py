"""Tìm ứng viên trong hộp thư. Chỉ tiêu đề chat mới xác nhận được @username."""
import logging
import re
import unicodedata
from urllib.parse import urlsplit
from playwright.sync_api import Error as BrowserError

import dom

LOG = logging.getLogger("streak")


def normalize_name(value):
    # Tên là văn bản thuần. Dấu ? và các ký tự khác không phải ký tự đại diện.
    return unicodedata.normalize("NFC", value.strip()).casefold()


def resolve_group(token, rows, cached):
    name = token.removeprefix("group:")
    matches = [key for key, row in rows.items() if normalize_name(row["nickname"]) == name]
    if len(matches) > 1:
        raise ValueError("Trùng tên nhóm, bỏ qua để tránh nhầm.")
    if cached:
        if cached not in rows or (matches and matches[0] != cached):
            raise ValueError("ID nhóm đã lưu không khớp. Không tự chuyển sang nhóm khác.")
        key = cached
    elif matches:
        key = matches[0]
    else:
        raise ValueError("Không tìm thấy tên nhóm trong hộp thư.")
    row = rows[key]
    if not row["conv"] or row["peer"] or not row["nickname"].strip():
        raise ValueError("Không có ID nhóm hoặc đây là tài khoản cá nhân.")
    if sum(normalize_name(r["nickname"]) == normalize_name(row["nickname"]) for r in rows.values()) != 1:
        raise ValueError("Tên nhóm hiện tại không duy nhất.")
    return key


def read_list(path):
    if not path.is_file():
        raise dom.Halt("Thiếu friends.txt. Không tự chuyển sang gửi cho cả hộp thư.")
    targets = {}
    for line_no, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(("#", "\\#")):
            continue
        if line.casefold().startswith("group:"):
            name = normalize_name(line.partition(":")[2])
            if not name:
                raise dom.Halt(f"friends.txt dòng {line_no} thiếu tên nhóm.")
            targets["group:" + name] = None
            continue
        if not re.fullmatch(r"@[a-zA-Z0-9_.]{1,32}", line) or line.endswith("."):
            raise dom.Halt(f"friends.txt dòng {line_no} không hợp lệ. Dùng @username hoặc group: tên nhóm.")
        targets[line.lower()] = None
    if not targets:
        raise dom.Halt("friends.txt trống. Không có người nhận.")
    return tuple(targets)


def lookup(page, peer):
    """Trang công khai chỉ gợi ý dòng cần mở. Không dùng tên này để quyết định gửi."""
    response = page.goto("https://www.tiktok.com/" + peer, wait_until="domcontentloaded", timeout=30000)
    if response and response.status == 429:
        raise dom.Halt("TikTok giới hạn tần suất khi tra hồ sơ. Dừng lượt này.")
    try:
        dom.visible(page, dom.PROFILE_SUBTITLE).first.wait_for(timeout=8000)
    except BrowserError:
        pass
    if dom.visible(page, dom.CHALLENGE).count() or re.search(
            r"/(verify|captcha|challenge|login)(/|$)", urlsplit(page.url).path, re.I):
        raise dom.Halt("TikTok yêu cầu xác minh khi tra hồ sơ. Kiểm tra bằng --login.")
    if urlsplit(page.url).hostname not in ("www.tiktok.com", "tiktok.com"):
        raise dom.Halt("Trang hồ sơ chuyển khỏi TikTok.")
    labels = [t.strip() for t in dom.visible(page, dom.PROFILE_TITLE + "," + dom.PROFILE_SUBTITLE).all_inner_texts()]
    if not any("@" + t.lower().lstrip("@") == peer for t in labels):
        return "", ""
    nick = next((t.casefold() for t in labels if "@" + t.lower().lstrip("@") != peer), "")
    imgs = dom.visible(page, dom.PROFILE_PHOTO)
    pic = urlsplit(imgs.first.get_attribute("src") or "").path.split("~")[0] if imgs.count() else ""
    return nick, pic


def resolve(peer, rows, cached, hint):
    """Một ID đã xác minh hoặc một ứng viên duy nhất. Không đoán khi tên trùng."""
    if cached and cached in rows and not rows[cached]["group"]:
        return cached
    nick, photo = hint
    choices = {key: row for key, row in rows.items()
               if not row["group"] and row["peer"] in ("", peer)}
    for test in (lambda r: r["peer"] == peer,
                 lambda r: photo and r["avatar"] == photo,
                 lambda r: nick and r["nickname"].casefold() == nick):
        found = [key for key, row in choices.items() if test(row)]
        if len(found) == 1:
            return found[0]
        if found:
            raise ValueError("Trùng nhiều cuộc trò chuyện, bỏ qua.")
    raise ValueError("Không tìm được dòng chat phù hợp. Kiểm tra @username và hộp thư.")
