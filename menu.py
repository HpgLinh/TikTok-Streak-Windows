"""Menu cục bộ. Không có lệnh gửi trực tiếp trong menu này."""
from pathlib import Path
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run():
    print("\nTikTok Streak  •  Windows\n")
    print("Đăng nhập, sửa danh sách và quét thử trước khi bật lịch.")
    print("Nhấp phải biểu tượng ngọn lửa cạnh đồng hồ để bật hoặc tắt lịch.")
    while True:
        print("\n1. Đăng nhập TikTok\n2. Sửa danh sách\n3. Quét thử có cửa sổ")
        print("4. Xem nhật ký\n5. Mở biểu tượng khay hệ thống\n0. Thoát menu")
        choice = input("\nChọn số rồi nhấn Enter > ").strip()
        if choice == "0":
            return
        if choice in ("1", "3"):
            args = ["--login"] if choice == "1" else ["--dry-run", "--headed"]
            subprocess.run([sys.executable, "-X", "utf8", "main.py", *args], cwd=ROOT)
        elif choice in ("2", "4"):
            path = ROOT / ("friends.txt" if choice == "2" else "tiktok_streak.log")
            if path.exists():
                subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/notepad.exe"), str(path)])
            else:
                print("Chưa có tệp", path.name)
        elif choice == "5":
            subprocess.Popen([str(ROOT / "TikTokStreak.exe")], cwd=ROOT)


if __name__ == "__main__":
    try:
        run()
    except (EOFError, KeyboardInterrupt):
        pass
