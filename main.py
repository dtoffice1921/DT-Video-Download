import base64
import ipaddress
import os
import re
import socket
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="Video Shortcut Web API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "video_shortcut_downloads"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

COOKIE_FILE_PATH = Path(tempfile.gettempdir()) / "yt_cookies.txt"
FILE_TTL_SECONDS = 600  # Tự động xóa file tạm sau 10 phút
API_KEY = os.getenv("API_KEY", "").strip()


def setup_cookies_from_env() -> Optional[str]:
    """Giải mã biến môi trường COOKIES_BASE64 (nếu có) ra file tạm."""
    cookies_b64 = os.getenv("COOKIES_BASE64", "").strip()
    if not cookies_b64:
        return None
    try:
        raw = base64.b64decode(cookies_b64)
        COOKIE_FILE_PATH.write_bytes(raw)
        return str(COOKIE_FILE_PATH)
    except Exception:
        return None


def cleanup_old_files() -> None:
    """Xóa các file tạm quá thời hạn để tránh đầy ổ đĩa."""
    now = time.time()
    for f in DOWNLOAD_DIR.iterdir():
        if f.is_file():
            try:
                if now - f.stat().st_mtime > FILE_TTL_SECONDS:
                    f.unlink(missing_ok=True)
            except OSError:
                pass


def validate_public_url(url: str) -> str:
    """Kiểm tra URL hợp lệ và chặn truy cập địa chỉ mạng nội bộ (chống SSRF)."""
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=400, detail="Đường dẫn URL không hợp lệ.")

    hostname = parsed.hostname
    if not hostname:
        raise HTTPException(status_code=400, detail="Không xác định được tên miền.")

    if hostname in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
        raise HTTPException(status_code=400, detail="Không cho phép địa chỉ nội bộ.")

    try:
        ip_str = socket.gethostbyname(hostname)
        ip_obj = ipaddress.ip_address(ip_str)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
            raise HTTPException(status_code=400, detail="Không cho phép địa chỉ mạng nội bộ.")
    except socket.gaierror:
        raise HTTPException(status_code=400, detail="Không thể phân giải tên miền của URL.")

    return url


def sanitize_filename(title: str, ext: str = "mp4") -> str:
    cleaned = re.sub(r'[\\/*?:"<>|\r\n]+', "", title or "video").strip()
    cleaned = cleaned[:80] if cleaned else "video"
    return f"{cleaned}.{ext}"


class ExtractRequest(BaseModel):
    url: str
    quality: str = "auto"  # auto | 1080 | 720 | audio


@app.get("/", response_class=HTMLResponse)
def serve_home():
    index_path = Path(__file__).parent / "static" / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>Video Shortcut API đang chạy</h1>")
    return HTMLResponse(index_path.read_text(encoding="utf-8"))


@app.get("/health")
def health_check():
    return {"status": "ok", "yt_dlp_version": yt_dlp.version.__version__}


@app.post("/api/extract")
def extract_video(
    payload: ExtractRequest,
    request: Request,
    x_api_key: Optional[str] = Header(default=None),
):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Sai hoặc thiếu API Key.")

    url = validate_public_url(payload.url)
    quality = (payload.quality or "auto").lower().strip()

    # Dọn file cũ ở luồng nền
    threading.Thread(target=cleanup_old_files, daemon=True).start()

    cookie_path = setup_cookies_from_env()
    base_url = str(request.base_url).rstrip("/")
    # Render chạy sau reverse proxy HTTPS
    if request.headers.get("x-forwarded-proto") == "https" and base_url.startswith("http://"):
        base_url = "https://" + base_url[len("http://"):]

    common_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 20,
    }
    if cookie_path:
        common_opts["cookiefile"] = cookie_path

    # Bước 1: Thử lấy link trực tiếp (nhanh, không tốn băng thông server) nếu chọn auto hoặc 720
    if quality in ("auto", "720"):
        direct_opts = {
            **common_opts,
            "format": (
                "best[ext=mp4][acodec!=none][vcodec!=none][height<=720]/"
                "best[ext=mp4][acodec!=none][vcodec!=none]/"
                "best[acodec!=none][vcodec!=none]"
            ),
            "skip_download": True,
        }
        try:
            with yt_dlp.YoutubeDL(direct_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                direct_url = info.get("url")
                ext = info.get("ext", "mp4")
                # Chỉ trả direct link nếu là HTTP(S) file đơn (không phải m3u8 HLS)
                if direct_url and direct_url.startswith("http") and ".m3u8" not in direct_url:
                    title = info.get("title", "video")
                    return {
                        "status": "ok",
                        "mode": "direct",
                        "title": title,
                        "platform": info.get("extractor_key", "Unknown"),
                        "thumbnail": info.get("thumbnail"),
                        "duration": info.get("duration"),
                        "download_url": direct_url,
                        "filename": sanitize_filename(title, ext),
                    }
        except Exception:
            # Nếu không có stream gộp sẵn, chuyển sang bước tải và ghép bằng ffmpeg
            pass

    # Bước 2: Tải & ghép bằng ffmpeg trên server (cho YouTube 1080p, HLS, hoặc MP3)
    file_id = uuid.uuid4().hex
    out_template = str(DOWNLOAD_DIR / f"{file_id}.%(ext)s")

    if quality == "audio":
        merge_opts = {
            **common_opts,
            "format": "bestaudio/best",
            "outtmpl": out_template,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }
        expected_ext = "mp3"
    else:
        max_h = 720 if quality == "720" else 1080
        merge_opts = {
            **common_opts,
            "format": (
                f"bestvideo[ext=mp4][height<={max_h}]+bestaudio[ext=m4a]/"
                f"bestvideo[height<={max_h}]+bestaudio/"
                f"best[height<={max_h}]/best"
            ),
            "merge_output_format": "mp4",
            "outtmpl": out_template,
        }
        expected_ext = "mp4"

    try:
        with yt_dlp.YoutubeDL(merge_opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as e:
        msg = str(e)
        if "Sign in to confirm" in msg or "bot" in msg.lower():
            raise HTTPException(
                status_code=403,
                detail="Nền tảng yêu cầu xác minh (cookies). Hãy kiểm tra lại cấu hình COOKIES_BASE64.",
            )
        raise HTTPException(status_code=400, detail=f"Không thể xử lý video: {msg[:200]}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi máy chủ: {str(e)[:200]}")

    # Tìm file vừa tạo
    output_file = DOWNLOAD_DIR / f"{file_id}.{expected_ext}"
    if not output_file.exists():
        matches = list(DOWNLOAD_DIR.glob(f"{file_id}.*"))
        if not matches:
            raise HTTPException(status_code=500, detail="Không tìm thấy file sau khi xử lý.")
        output_file = matches[0]
        expected_ext = output_file.suffix.lstrip(".")

    title = info.get("title", "video")
    return {
        "status": "ok",
        "mode": "server_merged",
        "title": title,
        "platform": info.get("extractor_key", "Unknown"),
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "download_url": f"{base_url}/api/file/{output_file.name}",
        "filename": sanitize_filename(title, expected_ext),
    }


@app.get("/api/file/{file_name}")
def download_temp_file(file_name: str):
    # Kiểm tra tên file nghiêm ngặt (chỉ cho phép hex UUID + đuôi mp4/mp3/webm/m4a)
    if not re.fullmatch(r"[a-f0-9]{32}\.(mp4|mp3|webm|m4a)", file_name):
        raise HTTPException(status_code=400, detail="Tên file không hợp lệ.")

    file_path = DOWNLOAD_DIR / file_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File đã hết hạn hoặc không tồn tại.")

    media_type = "audio/mpeg" if file_name.endswith(".mp3") else "video/mp4"
    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        filename=file_name,
    )
