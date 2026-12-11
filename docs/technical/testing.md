# Kiểm thử

`make test` = `cd backend && uv run pytest -q` (hiện 16 test).
| File | Bao phủ |
|---|---|
| test_analytics.py | fact_lines, KPI, cashflow, P&L, RFM với API khoảng ngày |
| test_forecast.py | forecast chạy trên mock |
| test_signing.py | chữ ký TikTok/Shopee/Lazada |
| test_health_security.py | status_of, pace (tuần 1 = 127tr), hash mật khẩu |
| test_strategy.py | ROAS hoà vốn & hành động, khớp hashtag không nhiễu, mùa vụ ngày đôi |

Kiểm tra thủ công: build frontend; đăng nhập bằng cookie (`curl -c/-b`) và gọi endpoint; chụp màn hình trang (Chromium headless) kiểm tra không lỗi console/tràn ngang. Tạo user test thì xoá sau khi xong.
