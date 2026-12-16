# Hướng dẫn triển khai Web & iOS Shortcut tải video

Bộ mã nguồn này gồm trang web (FastAPI + `yt-dlp` + `ffmpeg`) và hướng dẫn tạo phím tắt (Shortcuts) trên iPhone mà **không cần cài a-Shell**.

> **Lưu ý sử dụng:** Chỉ dùng công cụ này để tải các video cá nhân, tài liệu học tập hoặc nội dung được phép tải về, tuân thủ bản quyền và điều khoản dịch vụ của từng nền tảng.

---

## Bước 1: Đưa mã nguồn lên GitHub

1. Giải nén file `video-shortcut-web.zip` trên máy tính.
2. Đăng nhập vào [GitHub.com](https://github.com) → bấm dấu **+** góc trên bên phải → chọn **New repository**.
3. Đặt tên kho chứa (ví dụ: `video-shortcut-web`), chọn **Private** hoặc **Public**, rồi bấm **Create repository**.
4. Bấm vào dòng **uploading an existing file**, kéo thả toàn bộ các file và thư mục `static` (bên trong thư mục vừa giải nén) lên GitHub, rồi bấm **Commit changes**.

---

## Bước 2: Triển khai miễn phí lên Render.com

1. Truy cập [Render.com](https://render.com) và đăng nhập bằng tài khoản GitHub.
2. Bấm **New +** → chọn **Web Service**.
3. Chọn kho chứa `video-shortcut-web` vừa tạo → bấm **Connect**.
4. Điền thông tin cấu hình:
   - **Name:** đặt tên tùy ý (ví dụ: `tai-video-cua-toi`).
   - **Language / Runtime:** chọn **Docker**.
   - **Instance Type:** chọn **Free**.
5. Bấm **Deploy Web Service** và chờ khoảng 3–5 phút để hệ thống tự cài đặt `ffmpeg` và `yt-dlp`.
6. Khi trạng thái hiện **Live**, bạn sẽ có đường link trang web dạng:
   `https://tai-video-cua-toi.onrender.com`

### Tùy chọn bảo mật & cấu hình nâng cao (trong mục Environment trên Render)
- `API_KEY` *(không bắt buộc)*: Đặt một mật khẩu bí mật nếu bạn chỉ muốn riêng mình gọi được API.
- `COOKIES_BASE64` *(không bắt buộc)*: Nếu YouTube yêu cầu xác minh tài khoản trên IP máy chủ, bạn có thể mã hóa file `cookies.txt` sang chuỗi Base64 rồi dán vào biến môi trường này.

---

## Bước 3: Tạo iOS Shortcut trên iPhone (làm 1 lần duy nhất)

1. Mở ứng dụng **Phím tắt (Shortcuts)** trên iPhone → bấm dấu **+** để tạo phím tắt mới, đặt tên là **Tải Video**.
2. Bấm biểu tượng chữ **i** (Thông tin) ở dưới cùng → bật **Hiển thị trong Bảng chia sẻ (Show in Share Sheet)**.
3. Ở dòng đầu tiên *"Nhận Bất kỳ từ Bảng chia sẻ"*, bấm vào chữ **Bất kỳ** → bỏ chọn hết, chỉ tick chọn **URL**.
4. Lần lượt tìm và thêm **5 tác vụ** sau theo đúng thứ tự:

   - **Tác vụ 1 — Lấy nội dung của URL (Get Contents of URL):**
     - URL: `https://tai-video-cua-toi.onrender.com/api/extract` *(thay bằng link Render của bạn)*
     - Bấm mũi tên mở rộng:
       - **Phương thức (Method):** `POST`
       - **Nội dung yêu cầu (Request Body):** `JSON`
       - Thêm 2 trường mới:
         - Khóa `url` (Văn bản) → chọn biến **Đầu vào phím tắt (Shortcut Input)**
         - Khóa `quality` (Văn bản) → gõ `auto` *(hoặc `1080` nếu luôn muốn ghép HD 1080p)*

   - **Tác vụ 2 — Lấy giá trị từ điển (Get Dictionary Value):**
     - Chọn **Lấy Giá trị cho** khóa: `download_url`
     - Trong: **Nội dung của URL** (kết quả từ Tác vụ 1)

   - **Tác vụ 3 — Lấy nội dung của URL (Get Contents of URL):**
     - URL: chọn **Giá trị từ điển** (kết quả từ Tác vụ 2)
     - Phương thức: giữ mặc định `GET`

   - **Tác vụ 4 — Lưu vào Album ảnh (Save to Photo Album):**
     - Lưu **Nội dung của URL** (kết quả từ Tác vụ 3) vào **Gần đây (Recents)**.

   - **Tác vụ 5 — Hiển thị thông báo (Show Notification):**
     - Nội dung: `Đã tải và lưu video xong!`

5. Bấm **Xong (Done)**. Từ giờ khi xem video trên TikTok, Facebook, YouTube..., bạn chỉ cần bấm **Chia sẻ (Share) → Tải Video**.

---

## Bước 4: Gắn nút cài Shortcut lên trang web (nếu muốn chia sẻ)

1. Trong ứng dụng **Phím tắt**, nhấn giữ vào phím tắt **Tải Video** → chọn **Chia sẻ (Share) → Sao chép liên kết iCloud (Copy iCloud Link)**.
2. Mở file `static/index.html` trên GitHub, tìm dòng `<a class="btn-shortcut" href="#" ...>` và thay dấu `#` bằng đường link iCloud vừa sao chép.
3. Lưu lại (Commit) — Render sẽ tự cập nhật trang web sau vài phút.

---

## Cách cập nhật khi TikTok / YouTube thay đổi thuật toán

Bạn **không cần sửa lại phím tắt trên iPhone**. Chỉ cần vào trang quản trị của dịch vụ trên **Render.com** → bấm **Manual Deploy → Clear build cache & deploy**. Hệ thống sẽ tự tải phiên bản `yt-dlp` mới nhất.
