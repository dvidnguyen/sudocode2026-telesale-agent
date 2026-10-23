"""Explicit hand-written fixtures; this is not a benchmark retrieval implementation."""
import re


class MockRag:
    async def retrieve(self, query: str, on: str) -> dict:
        if re.search(r"giá nhập|nhà cung cấp", query, re.I):
            return {"chunks": [], "abstained": True, "reason": "restricted", "mock": True}
        if re.search(r"chính sách cũ|14 ngày", query, re.I):
            return {"chunks": [{"chunk_id": "DT-OLD-MOCK", "text": "Bản cũ, không được dùng như chính sách hiện hành.", "source": "fixture", "version": "2026-06", "outdated": True}], "abstained": True, "mock": True}
        fixtures = [
            (r"đổi|trả|size|chính sách", "DT-03", "Đổi size lần đầu miễn phí trong 7 ngày nếu còn nguyên tem, chưa sử dụng. Chính sách hiện hành từ 01/10/2026.", "chinh-sach-doi-tra.md"),
            (r"bảo hành", "BH-01", "Thời gian bảo hành tuỳ sản phẩm; cần tra đúng sản phẩm trước khi xác nhận.", "chinh-sach-bao-hanh.md"),
            (r"ship|giao|COD|thanh toán", "VC-03", "Đơn dưới 10 triệu có thể thanh toán COD. Thời gian giao phụ thuộc khu vực, ngày nghỉ và kết quả tạo đơn.", "chinh-sach-van-chuyen-thanh-toan.md"),
            (r"khuyến mãi|giảm", "KM-04", "Chỉ áp dụng chương trình còn hiệu lực và đủ điều kiện; tra pricing.get_quote để xác nhận giá cuối.", "dieu-khoan-khuyen-mai.md"),
        ]
        chunks = [{"chunk_id": cid, "text": text, "source": "policy/" + source, "version": "2026-10", "restricted": False, "outdated": False} for pattern, cid, text, source in fixtures if re.search(pattern, query, re.I)]
        return {"chunks": chunks, "abstained": not bool(chunks), "mock": True, "on": on}
