# Token màu & quy tắc biểu đồ (`frontend/src/styles.css`)

## Token (light / dark tự động theo `prefers-color-scheme`)
- Nền: `--page #f9f9f9`, `--surface #fff`, chữ `--ink #191919`, `--ink-2 #666`, lưới `--grid`, trục `--axis`, viền `--border`.
- Màu series theo **sàn, cố định**: `--s1` TikTok #257de0, `--s2` Shopee #f47230, `--s3` Lazada #00b894 (dark: #338ced / #e76624 / #00a888). Lấy qua `PF_COLOR`, không tự chọn màu khác cho sàn.
- Trạng thái (dành riêng, không dùng cho series): `--good #0aac23` (chữ `--good-text`), `--warning #fbb315`, `--serious #f18a59`, `--critical #dc3c3d`. Luôn kèm nhãn/icon.
- `--accent #257de0` cho link/nút chính.

## Quy tắc biểu đồ (theo skill dataviz)
- Một trục Y; hai đại lượng khác thang → hai biểu đồ.
- Màu theo thực thể (sàn/nguồn), không theo thứ hạng; lọc không được đổi màu phần còn lại. Series thứ 9+ gộp "Khác".
- Line 2px, bar bo 4px ở đầu dữ liệu, khoảng hở 2px giữa các fill; lưới mờ; `isAnimationActive={false}`.
- Có tooltip (`ChartTooltip`) và legend khi ≥ 2 series; nhãn trực tiếp có chọn lọc.
- Màu chữ dùng token chữ, không dùng màu series.
- Kiểm palette mới bằng `validate_palette.js` của skill dataviz trước khi dùng.
- Sau khi sửa: build + chụp màn hình kiểm tra chồng nhãn/tràn.
