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

DEFAULT_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Tải Video & iOS Shortcut</title>
  <style>
    :root {
      --bg: #0f172a;
      --card: #1e293b;
      --text: #f8fafc;
      --muted: #94a3b8;
      --primary: #3b82f6;
      --primary-hover: #2563eb;
      --border: #334155;
      --success: #10b981;
      --error: #ef4444;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
    }
    .container {
      width: 100%;
      max-width: 540px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 28px;
      box-shadow: 0 20px 45px rgba(0,0,0,0.35);
    }
    h1 { font-size: 1.5rem; margin-bottom: 6px; text-align: center; }
    .subtitle {
      color: var(--muted);
      font-size: 0.92rem;
      text-align: center;
      margin-bottom: 22px;
    }
    .input-group { display: flex; gap: 8px; margin-bottom: 12px; }
    input[type="url"] {
      flex: 1;
      padding: 12px 14px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: #0f172a;
      color: var(--text);
      font-size: 0.95rem;
      outline: none;
    }
    input[type="url"]:focus { border-color: var(--primary); }
    .controls { display: flex; gap: 10px; margin-bottom: 16px; }
    select {
      flex: 1;
      padding: 11px 12px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: #0f172a;
      color: var(--text);
      font-size: 0.92rem;
    }
    button {
      padding: 12px 18px;
      border: none;
      border-radius: 10px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.2s, opacity 0.2s;
    }
    .btn-primary { background: var(--primary); color: #fff; width: 100%; }
    .btn-primary:hover { background: var(--primary-hover); }
    .btn-primary:disabled { opacity: 0.6; cursor: not-allowed; }
    .btn-secondary { background: #334155; color: var(--text); }
    .btn-secondary:hover { background: #475569; }
    .status {
      margin-top: 14px;
      font-size: 0.9rem;
      text-align: center;
      min-height: 22px;
    }
    .status.error { color: var(--error); }
    .status.info { color: var(--muted); }
    .result-card {
      display: none;
      margin-top: 18px;
      padding: 16px;
      background: #0f172a;
      border: 1px solid var(--border);
      border-radius: 12px;
    }
    .result-card img {
      width: 100%;
      max-height: 220px;
      object-fit: cover;
      border-radius: 8px;
      margin-bottom: 12px;
    }
    .result-title {
      font-weight: 600;
      font-size: 0.98rem;
      margin-bottom: 6px;
      line-height: 1.4;
    }
    .result-meta {
      font-size: 0.82rem;
      color: var(--muted);
      margin-bottom: 14px;
    }
    .btn-download {
      display: block;
      text-align: center;
      text-decoration: none;
      background: var(--success);
      color: #fff;
      padding: 12px;
      border-radius: 10px;
      font-weight: 600;
    }
    .shortcut-box {
      margin-top: 24px;
      padding-top: 18px;
      border-top: 1px solid var(--border);
      text-align: center;
    }
    .shortcut-box p {
      font-size: 0.86rem;
      color: var(--muted);
      margin-bottom: 10px;
    }
    .btn-shortcut {
      display: inline-block;
      text-decoration: none;
      background: #334155;
      color: #fff;
      padding: 10px 18px;
      border-radius: 10px;
      font-size: 0.9rem;
      font-weight: 600;
    }
    .btn-shortcut:hover { background: #475569; }
  </style>
</head>
<body>
  <div class="container">
    <h1>Tải Video Nhanh</h1>
    <p class="subtitle">Hỗ trợ TikTok, YouTube, Facebook, Instagram... & iOS Shortcut</p>

    <div class="input-group">
      <input type="url" id="urlInput" placeholder="Dán đường link video vào đây..." />
      <button type="button" class="btn-secondary" id="pasteBtn">Dán</button>
    </div>

    <div class="controls">
      <select id="qualitySelect">
        <option value="auto">Tự động (Nhanh nhất)</option>
        <option value="1080">1080p HD (Ghép âm thanh)</option>
        <option value="720">720p Tiêu chuẩn</option>
        <option value="audio">Chỉ tải âm thanh (MP3)</option>
      </select>
    </div>

    <button type="button" class="btn-primary" id="submitBtn">Lấy link tải</button>
    <div class="status info" id="statusText"></div>

    <div class="result-card" id="resultCard">
      <img id="thumbImg" src="" alt="Thumbnail" style="display:none;" />
      <div class="result-title" id="videoTitle"></div>
      <div class="result-meta" id="videoMeta"></div>
      <a id="downloadLink" class="btn-download" href="#" target="_blank" rel="noopener">Tải xuống ngay</a>
    </div>

    <div class="shortcut-box">
      <p>Dùng iPhone? Cài phím tắt để tải trực tiếp từ nút Chia sẻ:</p>
      <a class="btn-shortcut" href="#" id="shortcutBtn" onclick="if(this.getAttribute('href')==='#'){alert('Hãy thay đường link iCloud Shortcut của bạn vào file index.html!'); return false;}">
        + Cài đặt iOS Shortcut
      </a>
    </div>
  </div>

  <script>
    const urlInput = document.getElementById("urlInput");
    const qualitySelect = document.getElementById("qualitySelect");
    const submitBtn = document.getElementById("submitBtn");
    const pasteBtn = document.getElementById("pasteBtn");
    const statusText = document.getElementById("statusText");
    const resultCard = document.getElementById("resultCard");
    const thumbImg = document.getElementById("thumbImg");
    const videoTitle = document.getElementById("videoTitle");
    const videoMeta = document.getElementById("videoMeta");
    const downloadLink = document.getElementById("downloadLink");

    pasteBtn.addEventListener("click", async () => {
      try {
        const text = await navigator.clipboard.readText();
        if (text) urlInput.value = text.trim();
      } catch {
        urlInput.focus();
      }
    });

    submitBtn.addEventListener("click", async () => {
      const url = urlInput.value.trim();
      if (!url) {
        statusText.className = "status error";
        statusText.textContent = "Vui lòng dán đường link video trước.";
        return;
      }

      submitBtn.disabled = true;
      resultCard.style.display = "none";
      statusText.className = "status info";
      statusText.textContent = "Đang xử lý video (nếu server vừa ngủ đông sẽ mất ~30 giây)...";

      try {
        const res = await fetch("/api/extract", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url, quality: qualitySelect.value })
        });
        const data = await res.json();

        if (!res.ok) {
          throw new Error(data.detail || "Không thể lấy link video.");
        }

        videoTitle.textContent = data.title || "Video";
        const mins = data.duration ? `${Math.floor(data.duration / 60)}:${String(Math.floor(data.duration % 60)).padStart(2, "0")}` : "";
        videoMeta.textContent = [data.platform, mins ? `Thời lượng: ${mins}` : ""].filter(Boolean).join(" • ");

        if (data.thumbnail) {
          thumbImg.src = data.thumbnail;
          thumbImg.style.display = "block";
        } else {
          thumbImg.style.display = "none";
        }

        downloadLink.href = data.download_url;
        downloadLink.setAttribute("download", data.filename || "video.mp4");
        resultCard.style.display = "block";
        statusText.textContent = "";
      } catch (err) {
        statusText.className = "status error";
        statusText.textContent = err.message;
      } finally {
        submitBtn.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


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
    """Tự động tìm index.html ở static/ hoặc thư mục gốc; nếu thiếu dùng giao diện tích hợp sẵn."""
    base_dir = Path(__file__).parent
    for candidate in (base_dir / "static" / "index.html", base_dir / "index.html"):
        if candidate.exists():
            return HTMLResponse(candidate.read_text(encoding="utf-8"))
    return HTMLResponse(DEFAULT_HTML)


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

    threading.Thread(target=cleanup_old_files, daemon=True).start()

    cookie_path = setup_cookies_from_env()
    base_url = str(request.base_url).rstrip("/")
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