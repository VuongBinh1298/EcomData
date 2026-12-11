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

## P&L (`core.pnl`)
GMV → − voucher shop = DT thuần → − giá vốn → − hoa hồng/thanh toán/dịch vụ → − ship → − mất do hoàn = LN trước ads → − ads = **LN ròng**. Gom theo `day|week|month` và theo sàn.
