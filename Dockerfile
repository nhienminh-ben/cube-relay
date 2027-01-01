FROM python:3.11-slim

# Cai ffmpeg (can thieu giai dem + dong goi AVI MJPEG + PCM) + curl/unzip (de cai Deno)
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates curl unzip && rm -rf /var/lib/apt/lists/*

# Cai Deno (JS runtime cho yt-dlp giai ma thu thach YouTube tren IP cloud; yt-dlp tu nhan dien deno trong PATH)
RUN curl -fsSL -o /tmp/deno.zip "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-unknown-linux-gnu.zip" \
 && unzip -q /tmp/deno.zip -d /usr/local/bin && chmod +x /usr/local/bin/deno && rm -f /tmp/deno.zip

WORKDIR /app

# Copy ma cau noi + metadata Space + file cookies (cookies.txt rong = chua dat cookies)
COPY app.py README.md cookies.txt /app/

# Cai yt-dlp (lay link YouTube)
RUN pip install --no-cache-dir --upgrade "yt-dlp[default]"

# Cong ma HF Space biet goi den
EXPOSE 7860

# Bien truong cookies (nhap trong HF Space Settings -> Secrets, hoac mount file cookies.txt)
ENV YT_COOKIES=""
ENV CUBE_FFMPEG=""

# Chay cau noi tren cong 7860
CMD ["sh", "-c", "python app.py --port ${PORT:-7860}"]
