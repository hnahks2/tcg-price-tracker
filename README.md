# Theo dõi giá TCG

Web xem giá Market TCGplayer (nguồn: tcgcsv.com) của **mọi sản phẩm Pokémon TCG tiếng Anh đã phát hành** (thẻ + sealed) và lịch sử thay đổi mỗi ngày.

- **Xem web:** https://hnahks2.github.io/tcg-price-tracker/
- **Tự cập nhật:** 04:07 và 08:07 sáng mỗi ngày (giờ VN) qua GitHub Actions.
- **Set hiện đầu danh sách:** sửa `config.json` → `"featured"` (groupId tra trong `data/groups.json`).
- **Giới hạn set:** `"sets"` để `"all"` là lấy tất cả; Ghi tên set hoặc groupId (tra trong `data/groups.json`), ví dụ `[24722, "latest"]`.
  Lưu file là tự chạy lấy giá ngay.
- **Chạy tay:** tab **Actions** → *Cập nhật giá hằng ngày* → **Run workflow**.
