# Theo dõi giá TCG

Web xem giá TCGplayer (nguồn: tcgcsv.com) và lịch sử thay đổi mỗi ngày.

- **Xem web:** https://hnahks2.github.io/tcg-price-tracker/
- **Tự cập nhật:** 04:07 và 08:07 sáng mỗi ngày (giờ VN) qua GitHub Actions.
- **Đổi / thêm set:** sửa `config.json` → `"sets"`. Ghi tên set hoặc groupId (tra trong `data/groups.json`), ví dụ `[24722, "latest"]`.
  Lưu file là tự chạy lấy giá ngay.
- **Chạy tay:** tab **Actions** → *Cập nhật giá hằng ngày* → **Run workflow**.
