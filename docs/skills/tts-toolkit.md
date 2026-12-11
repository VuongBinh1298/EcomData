# TTS Open Toolkit (TikTok Shop)

- Cài: `npm install -g @tts-open-toolkit/cli` (v0.1.7, Node 22 qua nvm trong WSL). `tts_open_toolkit skill add --agent cc` → 7 skill trong `~/.claude/skills`:
  `tts-openapi-guide` (OAS đầy đủ theo module — dùng khi cần endpoint/field chính xác), `tts-openapi-faq-index`, `tts-openapi-sandbox-materials`, `tts-developer-onboarding-guide`, `tts-open-platform-glossary`, `tts-seller-university-basic-knowledge-index`, `tts-open-toolkit`.
- Giới hạn: trên Linux `doctor` báo không có credential store → `auth login`/lệnh sandbox cần chạy trên Windows/macOS. CLI gửi telemetry ẩn danh.
- **Không chạy `tts_open_toolkit setup cc`** (thêm hook ghi log prompt).
- TikTok Shop OpenAPI **không có** endpoint quảng cáo trả phí; ads lấy qua TikTok Marketing API (xem tiktok-for-business.md).
- Khi viết/sửa `connectors/tiktok.py` hoặc `sandbox/tiktok.py`: tra skill `tts-openapi-guide`, ưu tiên version API mới nhất áp dụng được; cập nhật sandbox cho khớp.
- Lấy key production: skill `tts-developer-onboarding-guide` (seller custom app vs ISV, redirect URL, scopes, review).
