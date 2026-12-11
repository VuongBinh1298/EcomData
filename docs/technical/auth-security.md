# Auth & bảo mật

- Mật khẩu: scrypt (`security.hash_password/verify_password`), chính sách ≥ 8 ký tự có chữ + số.
- Session: token ngẫu nhiên, lưu **hash** trong `user_sessions`, cookie `sa_session` httpOnly, SameSite=Lax, 7 ngày (`session_days`).
- Throttle: 5 lần sai / user+IP → khoá 5 phút (bộ nhớ process).
- Dependencies: `current_user` (401), `require_admin` (403).
- Admin duy nhất: `cd backend && uv run python -m app.bootstrap create-admin <tên>` — từ chối nếu đã có admin; mật khẩu sinh ngẫu nhiên in **một lần**. API ép `role=seller`, chặn sửa/xoá admin.
- Secret cấu hình: Fernet với khoá dẫn xuất từ `APP_SECRET_KEY` (`.env`). Mất khoá → phải nhập lại các key. API trả giá trị mask.
- `.env` chứa DB URL, APP_SECRET_KEY, key mặc định; không commit, không in ra.
- OAuth TikTok: chỉ admin khởi tạo/exchange; callback công khai chỉ nhận `code`.
- Cấm: lưu mật khẩu admin/sudo; chạy `tts_open_toolkit setup cc`; gọi API ads có ghi (tạo/sửa/tạm dừng campaign) khi user chưa yêu cầu.
