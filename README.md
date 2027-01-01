---
title: Cube S3 YouTube Relay
emoji: 📺
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# Cube S3 YouTube Relay (HF Space)

Cầu nối YouTube -> ESP32-S3 Cube Display (AVI MJPEG + PCM 16-bit). Chạy trên cổng **7860**.

## Triển khai (1 lần)

1. Tạo một **Space** mới trên Hugging Face, chọn **SDK: Docker** (Blank).
2. Upload 4 file trong thư mục này: `Dockerfile`, `app.py`, `README.md`, `cookies.txt`.
3. (Khuyến khích, tránh YouTube chặn IP cloud) Thêm cookies YouTube:
   - Cách A: Space **Settings -> Variables and secrets -> New secret**:
     tên `YT_COOKIES`, giá trị = **toàn bộ nội dung** file `cookies.txt` (định dạng Netscape, xuất bằng tiện ích "Get cookies.txt LOCALLY").
   - Cách B: mở `cookies.txt` trong repo Space rồi dán nội dung cookies vào, commit.
4. Space tự build. Khi trạng thái **Running**, địa chỉ truy cập có dạng:
   `https://<ten-user>-<ten-space>.hf.space`
5. Trong trang web của Cube (tab **YouTube** -> khung **Cau noi**), nhập địa chỉ Space (có thể dán cả `https://...`).
   Cube tự dùng HTTPS (cổng 443).

## Kiểm tra nhanh

- `https://<ten-space>.hf.space/health` -> `{"ok":true,"ffmpeg":true,"yt_dlp":true,"cookies":true,...}`
- Cube bấm **Thu ket noi** ở khung Cau noi để kiểm tra `ffmpeg` / `yt-dlp` / cookies.

## Ghi chú

- Cần **ffmpeg** (Dockerfile đã cài), **yt-dlp** (pip) và **Deno** (JS runtime để yt-dlp giải mã thách thức YouTube - Dockerfile tự cài).
- Mỗi lúc chỉ 1 luồng: yêu cầu mới sẽ dừng luồng cũ.
- `cookies.txt` để trống trong repo là bình thường; khi trống app sẽ bỏ qua file này và chỉ dùng biến `YT_COOKIES`.
- Nếu `/health` báo `"cookies": false`: chưa cấu hình `YT_COOKIES` hoặc file `cookies.txt` còn trống.
