# Dòng tiền & P&L

## Nhóm tiền (`core.cashflow`)
| Nhóm | Điều kiện |
|---|---|
| Đã về ví | có bản ghi `settlements` (amount) |
| Chờ đối soát | đã giao/hoàn tất, chưa settle (giá trị = escrow_amount ước tính) |
| Đang giao | SHIPPED/PENDING/UNPAID |
| Mất do hoàn | RETURNED, số tiền âm trong settlement |
| GMV huỷ | CANCELLED (thông tin, không phải tiền) |

- Độ trễ đối soát = trung vị (settled_at − delivered_at) theo sàn → dự kiến ngày tiền về.
- **Quá hạn**: chưa settle sau (độ trễ + `overdue_grace_days`).
- **Lệch tiền**: |amount − escrow_amount| / escrow > `mismatch_tolerance_pct`.
- Lazada: phí chưa tách từ finance transactions → escrow ≈ GMV − voucher shop (giới hạn đã biết).

## Ví sàn (`analytics/wallet.py`, trang `/wallet`)
Nguồn: `wallet_transactions`, số tiền có dấu (tiền ra âm).
| Sàn | API | Dòng |
|---|---|---|
| Shopee | `payment/get_wallet_transaction_list` | mỗi giao dịch ví, có `current_balance` |
| TikTok | `finance/202309/withdrawals` | `SETTLE` (+), `WITHDRAW` (−); `REVERSE` coi là tiền vào, `TRANSFER` coi là tiền ra (chưa gặp trên shop thật). API trả amount dương → connector gán dấu |
| Lazada | `finance/transaction/details/get` + `finance/payout/status/get` | mỗi dòng phí/tiền hàng (khoá `transaction_number:fee_type`, `paid_status`) + mỗi kỳ payout = `PAYOUT` (−payout) |

| Nhóm | Điều kiện |
|---|---|
| Rút tiền | `transaction_type` bắt đầu `WITHDRAW`, hoặc `PAYOUT`, hoặc tab `wallet_withdrawals` / `payout` |
| Tiền vào | còn lại, `money_flow = MONEY_IN` (Shopee `ESCROW_VERIFIED_ADD`, TikTok `SETTLE`, Lazada amount > 0) |
| Tiền ra | còn lại (QC/Xu, điều chỉnh phí, phí Lazada, doanh thu âm) |
- Tổng nhóm = tổng `amount`, **bỏ** dòng trạng thái FAILED/CANCELLED/REJECTED (vẫn hiện ở bảng chi tiết). Lazada `Not Paid` vẫn cộng (là tiền đã ghi nhận, chờ kỳ trả).
- Số dư chỉ lấy từ API (`current_balance`, hiện chỉ Shopee), **không** tự cộng dồn; sàn không có thì `has_balance = false`. Đầu kỳ = balance_after − amount của giao dịch đầu kỳ (không có giao dịch → số dư giao dịch cuối trước kỳ). Cuối ngày = balance của giao dịch cuối ngày; ngày trống giữ số dư trước.
- Ngày theo giờ `settings.timezone`. Không thay thế `settlements` / `core.cashflow` (vẫn chỉ tính theo đơn).
- Đối chiếu 11/2026: TikTok `SETTLE` 234,7tr ≈ settlements theo đơn 235,8tr; Lazada dòng `paid` 7,42tr ≈ payout 7,67tr (lệch do kỳ trả trễ hơn ngày giao dịch).

## Dòng tiền tổng (`analytics/money.py`, trang `/money`)
Giai đoạn: `wallet` (trong ví/số dư sàn), `withdrawing` (lệnh rút chưa hoàn tất), và chưa về ví: `to_ship` (chờ lấy hàng/đóng gói), `shipping` (đang vận chuyển), `delivered` (đã giao, chờ hoàn tất/đối soát), `dispute` (trả hàng/hoàn tiền/tranh chấp), `other` (chưa khớp đơn).

| Sàn | Trong ví | Chưa về ví |
|---|---|---|
| Shopee | `current_balance` giao dịch ví cuối | `payment/get_income_detail` income_status=2 (Pending), `estimated_escrow_amount` (sau phí); tổng = `get_income_overview.pending_amount` (đã khớp 16/12/2026: 11.428.344) |
| TikTok | **công thức**: tổng `SETTLE` sau `WITHDRAW` gần nhất (API không có số dư; đã kiểm 7/7 tuần gần nhất: mỗi WITHDRAW = tổng SETTLE kể từ lần trước) | `finance/202507/orders/unsettled`, `est_settlement_amount` (ước tính của TikTok sau phí; có dòng âm do hoàn) |
| Lazada | tổng dòng `Not Paid` trong `transaction/details` (đã ghi nhận, chờ kỳ trả) | **ước tính**: đơn 90 ngày chưa có giao dịch tài chính nào, trừ CANCELLED/UNPAID và trạng thái kết thúc (`shipped_back_success`, `returned`, …), số tiền = `escrow_amount` của đơn (trước phí) |

- Giai đoạn của khoản chưa về ví (`stage_of`): lý do sàn trả thắng (có chữ RETURN/REFUND/Trả hàng/Hoàn tiền → `dispute`; TikTok `ORDER_DELIVERED_AND_AWAITING_SETTLEMENT` → `delivered`), sau đó theo trạng thái đơn chuẩn hoá (UNPAID/TO_SHIP → `to_ship`, SHIPPING → `shipping`, DELIVERED/COMPLETED → `delivered`, RETURNED hoặc raw có back/return → `dispute`); đơn chưa có trong DB: TikTok `WAITING_FOR_PACKAGE_DELIVERY` → `shipping`, còn lại `other`.
- `withdrawing`: giao dịch rút (WITHDRAW*) chưa SUCCESS/COMPLETED, không FAILED. PAYOUT Lazada không tính (đã nằm trong Not Paid).
- Mỗi lượt sync thay toàn bộ `pending_funds` của sàn; lỗi API → giữ ảnh chụp cũ, ghi `enrichment: pending: ...`. `money_daily` chốt tổng theo (ngày, sàn, giai đoạn) = giá trị lượt sync cuối ngày.

## P&L (`core.pnl`)
GMV → − voucher shop = DT thuần → − giá vốn → − hoa hồng/thanh toán/dịch vụ → − ship → − mất do hoàn = LN trước ads → − ads = **LN ròng**. Gom theo `day|week|month` và theo sàn.
