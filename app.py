#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cube_s3_hf_space.py  -  CAU NOI YouTube -> ESP32-S3 Cube Display chay tren Hugging Face Spaces (port 7860)

YEU CAU: pip install yt-dlp   va   cai ffmpeg o trong container (Dockerfile da sap xep).
BIEN MUON TRUONG: YT_COOKIES = noi dung cookies.txt (de yt-dlp --cookies, tranh bi YouTube chặn IP cloud).
                 Hoac copy file cookies.txt vao thu muc /app.

CU TRONG TRANG WEB CUA CUBE (tab YouTube) NHAP:
   https://<ten-space-cua-ban>.hf.space
   (mac cong 443, su dung HTTPS)
"""
import argparse
import json
import os
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

YT_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")
OPTS = {"allow_any_url": False, "direct": False, "token": ""}
LOCK = threading.Lock()
CUR = {"proc": None, "start": 0.0, "url": ""}

COOKIES_PATH = os.environ.get("CUBE_COOKIES_FILE", "/tmp/cube_cookies.txt")


def log(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def write_cookies():
    """Ghi YT_COOKIES ra cookies.txt neu co, tra ve duong dan file hoac None."""
    cookies = os.environ.get("YT_COOKIES", "").strip()
    if cookies:
        try:
            with open(COOKIES_PATH, "w", encoding="utf-8") as f:
                f.write(cookies)
            log("Da ghi cookies.txt (%d byte) tu bien truong YT_COOKIES" % len(cookies))
            return COOKIES_PATH
        except Exception as e:
            log("Khong ghi duoc cookies tu YT_COOKIES: %s" % e)
    # File cookies.txt dat canh app.py (place holder rong trong repo -> bo qua)
    try:
        if os.path.exists("cookies.txt") and os.path.getsize("cookies.txt") > 0:
            log("Tim thay file cookies.txt o thu muc hien tai")
            return "cookies.txt"
    except OSError:
        pass
    return None


def ffmpeg_path():
    return os.environ.get("CUBE_FFMPEG") or shutil.which("ffmpeg")


def valid_url(u):
    if OPTS["direct"] or OPTS["allow_any_url"]:
        return True
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    h = p.hostname.lower()
    return any(h == d or h.endswith("." + d) for d in YT_HOSTS)


def format_selector(height, audio_only):
    h = int(height)
    if audio_only:
        return "ba[abr<=160]/ba/b"
    return ("bv[height<=%d][vcodec^=avc1]+ba[abr<=128]/bv[height<=%d]+ba/b[height<=%d]/worst" % (h, h, h))


CLIENT_SETS = [
    ["tv_embedded", "web_embedded"],
    ["android_vr", "web_embedded"],
    ["ios", "web_embedded"],
    ["mweb", "web_safari"],
    ["android", "ios", "tv", "web_safari"],
]

def resolve(url, height, audio_only, cookies_path):
    if OPTS["direct"]:
        e = {"url": url, "headers": {}, "file": os.path.exists(url)}
        return e, e, os.path.basename(url), False

    import yt_dlp
    last_err = None

    for clients in CLIENT_SETS:
        log("Thu yt-dlp client=%s" % clients)
        ydl_opts = {
            "quiet": False,
            "no_warnings": False,
            "noplaylist": True,
            "skip_download": True,
            "format": format_selector(height, audio_only),
            "retries": 2,
            "socket_timeout": 20,
            "geo_bypass": True,
            "js_runtimes": {"deno": {}},
            "extractor_args": {
                "youtube": {
                    "player_client": clients,
                }
            },
        }
        if cookies_path:
            ydl_opts["cookiefile"] = cookies_path

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if info.get("entries"):
                info = info["entries"][0]

            top = info.get("http_headers") or {}
            v = a = None

            def ent(f):
                return {
                    "url": f["url"],
                    "headers": f.get("http_headers") or top,
                    "file": False,
                }

            fmts = info.get("requested_formats")
            if fmts:
                for f in fmts:
                    if not f.get("url"):
                        continue
                    if (f.get("vcodec") or "none") != "none":
                        v = ent(f)
                    if (f.get("acodec") or "none") != "none":
                        a = ent(f)
            elif info.get("url"):
                v = ent(info)
                if (info.get("acodec") or "none") != "none":
                    a = v

            if v is None and a is None:
                raise RuntimeError("yt-dlp khong tra ve link luong")

            return v, a, info.get("title") or "?", bool(info.get("is_live"))

        except Exception as e:
            last_err = e
            log("yt-dlp loi client=%s: %s" % (clients, str(e)[:300]))
            continue

    raise RuntimeError("yt-dlp khong lay duoc luong: %s" % str(last_err)[:250])

def build_cmd(v, a, size, fps, q, fit, rate, start, audio_only, no_audio, cookies_path):
    cmd = [ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-nostdin"]
    n_in = [0]

    def add(src):
        if start > 0:
            cmd.extend(["-ss", "%.3f" % start])
        if not src["file"]:
            cmd.extend(["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5", "-rw_timeout", "15000000"])
            if src["headers"]:
                cmd.extend(["-headers", "".join("%s: %s\r\n" % (k, x) for k, x in src["headers"].items())])
        cmd.extend(["-i", src["url"]])
        n_in[0] += 1
        return n_in[0] - 1

    vi = ai = None
    if audio_only:
        ai = add(a or v)
    else:
        vi = add(v)
        if not no_audio and a is not None:
            ai = vi if a is v else add(a)
    if vi is not None:
        if fit == "fill":
            sc = "scale=%d:%d:force_original_aspect_ratio=increase:flags=bicubic,crop=%d:%d" % (size, size, size, size)
        elif fit == "stretch":
            sc = "scale=%d:%d:flags=bicubic" % (size, size)
        else:
            sc = ("scale=%d:%d:force_original_aspect_ratio=decrease:flags=bicubic,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black"
                  % (size, size, size, size))
        cmd += ["-map", "%d:v:0" % vi, "-vf", "fps=%d,%s,format=yuvj420p" % (fps, sc), "-c:v", "mjpeg", "-q:v", str(q)]
    if ai is not None:
        cmd += ["-map", "%d:a:0" % ai, "-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le"]
    cmd += ["-f", "avi", "-flush_packets", "1", "pipe:1"]
    return cmd


def clampi(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(float(v))))
    except (TypeError, ValueError):
        return default


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"  # khong chunked: ESP32 doc thang than AVI sau header

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        b = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if OPTS["token"] and q.get("token") != OPTS["token"]:
            return self._json(403, {"ok": False, "msg": "Sai token"})
        if u.path == "/health":
            cookies_ok = write_cookies() is not None
            ytdlp = False
            try:
                import yt_dlp  # noqa: F401
                ytdlp = True
            except Exception:
                pass
            return self._json(200, {"ok": True, "ffmpeg": bool(ffmpeg_path()), "yt_dlp": ytdlp, "cookies": cookies_ok, "direct": OPTS["direct"]})
        if u.path != "/avi":
            return self._json(404, {"ok": False, "msg": "Not found"})
        url = q.get("url", "").strip()
        if not url or not valid_url(url):
            return self._json(400, {"ok": False, "msg": "Chi nhan link YouTube (youtube.com / youtu.be)"})
        if not ffmpeg_path():
            return self._json(500, {"ok": False, "msg": "May chay cau noi chua cai ffmpeg"})
        size = clampi(q.get("size"), 96, 240, 240)
        fps = clampi(q.get("fps"), 5, 30, 10)
        jq = clampi(q.get("q"), 2, 20, 7)
        rate = clampi(q.get("rate"), 8000, 24000, 16000)
        height = clampi(q.get("quality"), 144, 720, 360)
        start = clampi(q.get("start"), 0, 86400, 0)
        fit = q.get("fit", "fit") if q.get("fit") in ("fit", "fill", "stretch") else "fit"
        audio_only = q.get("audio_only") == "1"
        no_audio = q.get("audio") == "0"
        cookies_path = write_cookies()
        try:
            log("Yeu cau: %s (%s, %dx%d @%dfps, q=%d, cookies=%s)" % (url, "chi tieng" if audio_only else "hinh+tieng", size, size, fps, jq, "co" if cookies_path else "khong"))
            v, a, title, live = resolve(url, height, audio_only, cookies_path)
            log("Video: %s%s" % (title, " (LIVE)" if live else ""))
            cmd = build_cmd(v, a, size, fps, jq, fit, rate, 0 if live else start, audio_only, no_audio, cookies_path)
        except Exception as e:
            log("Loi lay luong: %s" % e)
            return self._json(502, {"ok": False, "msg": "Khong lay duoc luong: %s" % str(e)[:200]})

        with LOCK:  # chi 1 luong cung luc: luong cu bi dung
            old = CUR["proc"]
            if old is not None and old.poll() is None:
                try:
                    old.kill()
                except OSError:
                    pass
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
            CUR.update(proc=proc, start=time.time(), url=url)
        self.send_response(200)
        self.send_header("Content-Type", "video/x-msvideo")
        safe_title = title.encode("ascii", "replace").decode().replace("\r", " ").replace("\n", " ").strip()[:80]
        self.send_header("X-Title", safe_title)
        self.send_header("Connection", "close")
        self.end_headers()
        sent = 0
        try:
            while True:
                chunk = proc.stdout.read(4096)
                if not chunk:
                    break
                self.wfile.write(chunk)
                sent += len(chunk)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            if proc.poll() is None:
                try:
                    proc.kill()
                except OSError:
                    pass
            err = b""
            try:
                err = proc.stderr.read()
                proc.wait(timeout=3)  # don tien trinh (khong de lai zombie)
            except (OSError, subprocess.TimeoutExpired):
                pass
            for pipe in (proc.stdout, proc.stderr):
                try:
                    pipe.close()
                except OSError:
                    pass
            log("Ket thuc luong: da gui %.1f MB%s" % (sent / 1048576.0, (" | ffmpeg: " + err.decode("utf-8", "replace").strip()[-200:]) if err.strip() else ""))


def main():
    ap = argparse.ArgumentParser(description="Cau noi YouTube -> ESP32-S3 Cube (AVI MJPEG + PCM) cho Hugging Face Spaces")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=7860)
    ap.add_argument("--allow-any-url", action="store_true", help="Cho phep link khong phai YouTube (van qua yt-dlp)")
    ap.add_argument("--direct", action="store_true", help="url la link media TRUC TIEP (mp4, m3u8) hoac duong dan file: bo qua yt-dlp")
    ap.add_argument("--token", default="", help="Neu dat: Cube phai gui kem ?token=... (cai dat trong trang web cua Cube)")
    args = ap.parse_args()
    OPTS.update(allow_any_url=args.allow_any_url, direct=args.direct, token=args.token)
    write_cookies()
    print("=" * 60)
    print(" Cube S3 Relay (HF Space) dang chay tren cong %d" % args.port)
    print("  ffmpeg: %s" % (ffmpeg_path() or "KHONG TIM THAY - can cai ffmpeg trong Dockerfile"))
    print("  yt-dlp cookies: %s" % ("CO (tu YT_COOKIES hoac cookies.txt)" if write_cookies() else "KHONG"))
    print("  Trong trang web cua Cube (tab YouTube) nhap dia chi: <ten-space>.hf.space:443")
    print("  Hoac dung URL: https://<ten-space>.hf.space")
    print("=" * 60, flush=True)
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    srv.daemon_threads = True
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
