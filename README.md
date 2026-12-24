# TikTok Streak cho Windows

Gửi **Hi** mỗi ngày cho các cuộc trò chuyện TikTok bạn chọn. Ứng dụng chạy trên máy của bạn bằng Python và Playwright. Bạn quản lý lịch bằng biểu tượng ngọn lửa cạnh đồng hồ Windows.

**[Tải bản Windows v1.0.0](https://github.com/HpgLinh/TikTok-Streak-Windows/releases/download/v1.0.0/TikTok-Streak-Windows-v1.0.0.zip)** · [Xem mã nguồn](https://github.com/HpgLinh/TikTok-Streak-Windows) · [Giấy phép MIT](LICENSE)

> **Lịch gửi mặc định tắt.** Bản tải về không có tài khoản, cookie hay người nhận sẵn. TikTok Web có thể không hiện huy hiệu chuỗi, vì vậy bạn tự thêm hoặc xóa người nhận theo ứng dụng điện thoại. Gửi từ một phía không bảo đảm giữ được chuỗi.

## Cài đặt

Cần Windows 10 hoặc 11 x64, [Python 3.11–3.13 x64](https://www.python.org/downloads/windows/) có Python Launcher (`py`), kết nối mạng và tài khoản TikTok sử dụng được hộp thư web. Cài bằng tài khoản Windows của bạn, không cần chạy với quyền quản trị.

1. Tải ZIP ở trên, giải nén vào một thư mục riêng và mở **Setup.cmd**. Trình cài tạo môi trường Python riêng, cài Playwright và dùng Chrome đã cài sẵn hoặc tải Chromium. Lần đầu có thể mất vài phút.
2. Trong menu, chọn **1** để đăng nhập TikTok thủ công. Quét mã QR, tự hoàn tất xác minh rồi làm theo hai lời nhắc trong cửa sổ lệnh. Giữ trình duyệt mở cho đến khi công cụ lưu phiên xong.
3. Chọn **2** để sửa `friends.txt` bằng Notepad. Nhập các cuộc trò chuyện đã có trong hộp thư, mỗi dòng một mục. Lưu UTF-8. Ví dụ dưới đây chỉ minh họa cú pháp, hãy thay bằng thông tin của bạn.

   ```text
   # Cá nhân
   @ten_tai_khoan

   # Nhóm
   group: Tên nhóm của bạn
   ```

4. Chọn **3** để quét thử. Kiểm tra từng dòng **QUÉT THỬ** trong cửa sổ lệnh. Việc mở cuộc trò chuyện có thể đánh dấu tin nhắn đã xem. Chế độ này không nhập hoặc gửi tin nhắn.
5. Chỉ sau khi đối chiếu đúng người nhận, nhấp phải biểu tượng ngọn lửa → **Bật lịch gửi** và xác nhận. Nếu chưa thấy biểu tượng, bấm **^** cạnh đồng hồ. Có thể đóng cửa sổ lệnh sau khi thiết lập.

Để mở lại menu, chạy **TikTokStreak.cmd** hoặc nhấp phải biểu tượng → **Đăng nhập và quét thử…**. Bản cài nằm trong `%LOCALAPPDATA%\TikTokStreak`. Hãy sửa danh sách bằng menu của ứng dụng.

## Lịch gửi và giới hạn

- Windows Task Scheduler chạy tác vụ `TikTokStreak-Daily` lúc **00:05** theo giờ máy và kiểm tra lại **một phút sau khi đăng nhập Windows**. Máy phải bật, có mạng và đã đăng nhập Windows. Nếu Windows bỏ lỡ giờ chạy, tác vụ có thể chạy bù trong ngày. Không gửi bù cho ngày cũ.
- Công cụ đối chiếu @username trong tiêu đề chat. Với nhóm, công cụ kiểm tra tên, ID cuộc trò chuyện và dấu hiệu số thành viên. Tên nhóm trùng hoặc không chắc chắn sẽ bị bỏ qua. Mỗi nhóm chỉ nhận một tin chung.
- Công cụ chờ ngẫu nhiên 5–15 giây giữa các lần thử gửi. Nếu gặp CAPTCHA, phiên hết hạn hoặc giới hạn tần suất, chương trình dừng. Hãy đăng nhập lại bằng menu khi cần.
- SQLite ghi lượt trước khi nhấn Enter. Mỗi cuộc trò chuyện có **tối đa một lượt thử mỗi ngày** trong cùng bản cài. Nếu máy tắt giữa chừng, những lượt đã ghi sẽ không tự thử lại, kể cả khi chưa rõ kết quả. Hãy kiểm tra thủ công các mục `pending`, `uncertain` hoặc `failed`.
- `observed` nghĩa là đã thấy tin đi mới trên web. `already_visible` nghĩa là đã thấy tin Hi trong ngày và bỏ qua. Đây không phải xác nhận người nhận đã đọc. Tin bạn tự gửi có thể bị bỏ sót nếu chưa tải hoặc thiếu giờ. Không xóa cơ sở dữ liệu giữa ngày, chạy nhiều bản cài hoặc đổi đồng hồ để tránh gửi trùng.

## Quyền riêng tư

Dùng một tài khoản TikTok cho mỗi bản cài. Chỉ nhắn cho người đồng ý nhận tin. Đây là dự án độc lập, không liên kết với TikTok. Việc tự động hóa có thể bị TikTok hạn chế. Hãy kiểm tra quy định áp dụng cho tài khoản của bạn.

- Trình duyệt lưu hồ sơ riêng trong `tiktok_profile/`. Đăng nhập trực tiếp trên TikTok. Không gửi mật khẩu, OTP, mã QR hoặc cookie cho người khác.
- `friends.txt`, `state.sqlite3` và `tiktok_streak.log` chứa danh sách, ID, lịch sử hoặc thông tin trạng thái. Dữ liệu này nằm cục bộ. Công cụ có thể mở hồ sơ công khai trên TikTok để ghép người nhận lần đầu.
- Không đăng thư mục cài đặt, ảnh mã QR hay log chưa che thông tin riêng tư lên GitHub. Nếu báo lỗi, chỉ gửi thông báo lỗi đã ẩn tên và ID.

## Khắc phục và gỡ bỏ

| Tình huống | Cách xử lý |
| --- | --- |
| Windows chặn tệp tải xuống | Kiểm tra nguồn và mã trước. Nếu tin cậy, vào Properties của ZIP → Unblock nếu có, rồi giải nén lại. Tôn trọng chính sách quản trị trên máy công ty. |
| Thiếu Python | Cài Python x64 có launcher. Mở PowerShell, chạy `py -0p` để kiểm tra. |
| Đã có bản cài hoặc tác vụ cùng tên | Trình cài tránh ghi đè. Dùng menu của bản đang có hoặc gỡ bản cũ trước. |
| Không thấy nhóm, người nhận hay ô nhập | Kiểm tra TikTok Web, tên nhóm, @username và quyền nhắn tin. TikTok có thể đổi giao diện, các bộ chọn nằm trong `dom.py`. |
| Cần dừng | Nhấp phải ngọn lửa → **Tắt lịch gửi**. Thoát riêng biểu tượng vẫn giữ lịch. |
| Cần gỡ | Chọn **Gỡ cài đặt…** ở khay hệ thống hoặc **Settings → Apps → Installed apps → TikTok Streak**. **Yes** xóa cả dữ liệu riêng, **No** giữ dữ liệu, **Cancel** hủy. |

## Kiểm thử cho người phát triển

Từ thư mục mã nguồn sạch, chạy trong PowerShell. Các bài kiểm thử dùng hộp thư giả lập, không cần đăng nhập hoặc gửi tin thật.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m unittest -v
```

`setup.ps1 -Check` kiểm tra điều kiện cài đặt mà không đăng ký lịch. `Tray.cs` được biên dịch tại máy bằng .NET Framework của Windows. Bản phát hành chứa mã nguồn và tập lệnh cài đặt, không đóng gói tệp thực thi đã biên dịch sẵn.
