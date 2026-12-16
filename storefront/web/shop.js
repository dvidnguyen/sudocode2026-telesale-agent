"use strict"
// What is particular to this shop: which products have a photo, how they are grouped, names of codes, delivery wording.
const SHOP = {
  name: "Shop BTC",
  skus: ["SKU-AP-Y", "SKU-SN-RUN2", "SKU-MB-PUMP1", "SKU-AP-X", "SKU-AF-6L", "SKU-WF-RO9", "SKU-XM-4P", "SKU-AP-FLT-X"],
  // Home banners: a promotion shows only while the product's price or gift from the gateway says it runs. First = large.
  banners: [
    { sku: "SKU-AP-Y", photo: "banner-loc-khi", when: p => p.gifts.length, title: "Mua AirPure Y,<br>tặng màng lọc", text: (p, vnd) => `Máy lọc cho phòng đến ${p.attributes.room_area_m2} m², có khoá trẻ em. Giá ${vnd(p.price_vnd)}.`, plain: "Máy lọc không khí AirPure Y" },
    { sku: "SKU-SN-RUN2", photo: "SKU-SN-RUN2-DEN", when: p => p.price_vnd < p.list_price_vnd, title: p => `Giảm ${Math.round(100 - p.price_vnd / p.list_price_vnd * 100)}% giày RunLite`, text: (p, vnd) => `RunLite 2 Pro còn ${vnd(p.price_vnd)}, trừ cỡ 43. Mỗi số điện thoại một lần.`, plain: "Giày chạy bộ RunLite 2 Pro" },
  ],
  groups: [["gia-dung", "Đồ gia dụng", "gia-dung/"], ["me-be", "Mẹ và bé", "me-be"], ["thoi-trang", "Thời trang", "thoi-trang/"]],
  colors: { den: ["Đen", "#26272a"], trang: ["Trắng", "#f4f2ec"], xam: ["Xám", "#8f9193"] },
  photo: (sku, color) => sku === "SKU-SN-RUN2" ? `${sku}-${(color || "trang").toUpperCase()}` : sku,
  facts: a => [["Diện tích phòng", a.room_area_m2 && `đến ${a.room_area_m2} m²`], ["Tính năng", a.features], ["Khoá trẻ em", "child_safe_lock" in a && (a.child_safe_lock ? "có" : "không")], ["Số lõi lọc", a.stages], ["Chất liệu", a.material],
    ["Bảo hành", a.warranty_months && `${a.warranty_months} tháng`], ["Đổi trả", a.return_days && `trong ${a.return_days} ngày`]],
  line: a => a.features || a.material || (a.stages && `${a.stages} lõi lọc`) || (a.warranty_months && `bảo hành ${a.warranty_months} tháng`) || "màng lọc HEPA thay thế",
  // Section 1 of chinh-sach-van-chuyen-thanh-toan.md; the order total never includes delivery.
  ship: q => q.freeship || q.total_vnd >= 2000000 ? "Miễn phí" : "25.000đ nội thành, 35.000đ liên tỉnh",
  shipNote: q => q.freeship || q.total_vnd >= 2000000 ? "Hàng cồng kềnh như máy lọc nước phụ thu 30.000đ ngoài nội thành." : "Đơn từ 2.000.000đ được miễn phí giao. Phí giao chưa cộng vào tổng dưới đây.",
}
