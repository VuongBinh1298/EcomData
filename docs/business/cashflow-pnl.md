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

## P&L (`core.pnl`)
GMV → − voucher shop = DT thuần → − giá vốn → − hoa hồng/thanh toán/dịch vụ → − ship → − mất do hoàn = LN trước ads → − ads = **LN ròng**. Gom theo `day|week|month` và theo sàn.
