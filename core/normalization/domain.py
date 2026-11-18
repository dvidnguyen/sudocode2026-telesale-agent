from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

_LOGGER = logging.getLogger(__name__)

CATALOG_PATH = Path("BTC-Data-Vong1-TEAMS/catalog/products.json")
SPEECH_LEXICON_PATH = Path("core/speech/lexicon.json")


@dataclass(frozen=True)
class DomainCorrectionResult:
    text: str
    corrections_applied: tuple[tuple[str, str], ...] = ()


class DomainLexicon:
    """Dynamic lexicon loaded from product catalog and domain dictionary."""

    def __init__(self, catalog_path: Path | None = None, lexicon_path: Path | None = None) -> None:
        self.catalog_path = catalog_path or CATALOG_PATH
        self.lexicon_path = lexicon_path or SPEECH_LEXICON_PATH

        self.brand_names: set[str] = set()
        self.product_names: set[str] = set()
        self.sku_codes: set[str] = set()
        self.colors: set[str] = {
            "đen", "trắng", "đỏ", "xanh", "xanh dương", "xanh lá", "xám", "be", "hồng", "vàng", "nâu"
        }
        self.sizes: set[str] = {"XS", "S", "M", "L", "XL", "XXL", "2XL", "3XL"}
        self.ecommerce_terms: set[str] = {
            "size", "ship", "sale", "order", "inbox", "cod", "freeship", "voucher", "combo",
            "shop", "hotline", "link", "feedback", "review", "check", "rep"
        }
        self.asr_correction_map: dict[str, str] = {
            "xiao mi": "Xiaomi",
            "xao mi": "Xiaomi",
            "sao mi": "Xiaomi",
            "sau mi": "Xiaomi",
            "xào mi": "Xiaomi",
            "e pia": "AirPure",
            "e pia x": "AirPure X",
            "e pia y": "AirPure Y",
            "e pia mi ni": "AirPure Mini",
            "e pi x": "AirPure X",
            "e pi y": "AirPure Y",
            "e pi e": "AirPure Y",
            "ép bi e": "AirPure Y",
            "ép pi e": "AirPure Y",
            "ép bi y": "AirPure Y",
            "e pi mi ni": "AirPure Mini",
            "ép bi ni": "AirPure Mini",
            "ép pi mi ni": "AirPure Mini",
            "e pi pro": "AirPure Pro",
            "e pi pờ rồ": "AirPure Pro",
            "ka rô phi": "Karofi",
            "roca rô phi": "Karofi",
            "dô ca rô phi": "Karofi",
            "rô ca rô phi": "Karofi",
            "ru ca rô phi": "Karofi",
            "kang ga ru": "Kangaroo",
            "săn hao": "Sunhouse",
            "pa na sô níc": "Panasonic",
            "pan na sô ních": "Panasonic",
            "panatso nức": "Panasonic",
            "sen cô": "Senko",
            "sen kô": "Senko",
            "lóc en lóc": "Lock&Lock",
            "phi líp": "Philips",
            "run lai": "RunLite",
            "giun lai": "RunLite",
            "rum lai": "RunLite",
            "rung lai": "RunLite",
            "jun lai": "RunLite",
            "trắc kinh": "HikePro",
            "quanh bờ rếch": "Windbreak",
            "ùin bếch": "Windbreak",
            "ùn bếch": "Windbreak",
            "chích cô": "Chicco",
            "xe rối bác": "xe đẩy Joie Pact",
            "xe dôi bắt": "xe đẩy Joie Pact",
            "dôi bắt": "Joie Pact",
            "spech cha": "Spectra",
            "bình pi dơn": "bình Pigeon",
            "epx": "AirPure X",
            "fpe": "AirPure Y",
            "epe": "AirPure Y",
            "fpmini": "AirPure Mini",
            "fp mini": "AirPure Mini",
            "senco": "Senko",
            "senco ts16": "Senko TS16",
            "senco ts 16": "Senko TS16",
            "senco ts-16": "Senko TS16",
            "senko ts-16": "Senko TS16",
            "senko ts 16": "Senko TS16",
            "zocarofi": "Karofi",
            "roka rofi": "Karofi",
            "rokarofi": "Karofi",
            "rucarofi": "Karofi",
            "procarofi": "Karofi",
            "panasonic f409": "Panasonic F-409",
            "f409": "Panasonic F-409",
            "dc invector": "DC inverter",
            "dc investor": "DC inverter",
            "philips 6,2 lit": "nồi chiên Philips 6.2L",
            "philips 6,2 lít": "nồi chiên Philips 6.2L",
            "philips 6.2 lit": "nồi chiên Philips 6.2L",
            "philips 6.2 lít": "nồi chiên Philips 6.2L",
            "gia lô": "Zalo",
            "gia lo": "Zalo",
            "gia lô oa": "Zalo OA",
            "giao lô oa": "Zalo OA",
            "cê ô đê": "COD",
            "xê ô đê": "COD",
            "seo đê": "COD",
            "seo đen": "COD",
            "co đê": "COD",
            "sai zeo": "size L",
            "sai l": "size L",
            "sai m": "size M",
            "sai s": "size S",
            "sai xl": "size XL",
            "oét": "size S",
            "em nờ": "size M",
            "en lờ": "size L",
        }
        self._load()

    def _load(self) -> None:
        if self.catalog_path.exists():
            try:
                data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
                for prod in data.get("products", []):
                    if "brand" in prod and prod["brand"]:
                        self.brand_names.add(prod["brand"].strip())
                    if "name" in prod and prod["name"]:
                        self.product_names.add(prod["name"].strip())
                    if "sku" in prod and prod["sku"]:
                        self.sku_codes.add(prod["sku"].strip())
            except Exception as exc:
                _LOGGER.warning("Could not load catalog products.json: %s", exc)

        if self.lexicon_path.exists():
            try:
                data = json.loads(self.lexicon_path.read_text(encoding="utf-8"))
                terms = data.get("terms", {})
                for k in terms:
                    if len(k) > 2 and not k.isupper():
                        self.product_names.add(k)
                for w in data.get("loanwords", []):
                    self.ecommerce_terms.add(w.lower())
            except Exception as exc:
                _LOGGER.warning("Could not load speech lexicon.json: %s", exc)


class DomainCorrector:
    """Context-aware domain correction for telesale & e-commerce."""

    def __init__(self, lexicon: DomainLexicon | None = None) -> None:
        self.lexicon = lexicon or DomainLexicon()

    def correct(self, text: str) -> DomainCorrectionResult:
        if not text or not text.strip():
            return DomainCorrectionResult(text=text)

        applied: list[tuple[str, str]] = []
        out = text

        # 1. Sửa lỗi ASR tên thương hiệu và phonetic misspellings (dựa trên map âm thanh)
        for sound_err, standard in self.lexicon.asr_correction_map.items():
            pattern = rf"(?i)\b{re.escape(sound_err)}\b"
            if re.search(pattern, out):
                out = re.sub(pattern, standard, out)
                applied.append((sound_err, standard))

        # 1.5. Thử nghiệm Phân tích Âm vị (Phonetic Entity Matching)
        # Chỉ kích hoạt khi flag HARNESS_PHONETIC_ENTITY_MATCHING=on
        try:
            from core.normalization.entity_matching import normalize_with_phonetic_matching, PhoneticMatchingConfig
            cfg = PhoneticMatchingConfig.from_env()
            if cfg.enabled:
                out_phonetic, traces = normalize_with_phonetic_matching(out, config=cfg)
                if out_phonetic != out:
                    for tr in traces:
                        if tr.decision.value == "AUTO_CORRECT" and tr.original != tr.replacement:
                            applied.append((tr.original, tr.replacement))
                    out = out_phonetic
        except Exception as _exc:
            _LOGGER.debug("Phonetic entity matching skipped or failed: %s", _exc)

        # 2. Xử lý ngữ cảnh SIZE: "size m" -> "size M", "size s" -> "size S"
        # Tránh biến 'm' thành 'mình', 's' thành 'sao', 'l' thành 'lớn'
        def _fix_size(m: re.Match) -> str:
            prefix = m.group(1)
            raw_size = m.group(2).upper()
            std_size = f"{prefix} {raw_size}"
            applied.append((m.group(0), std_size))
            return std_size

        out = re.sub(
            r"(?i)\b(size|cỡ|sai)\s+([sml]|xl|xxl|2xl|3xl|\d{2})\b",
            _fix_size,
            out,
        )

        # 3. Xử lý ngữ cảnh MÀU SẮC: "còn màu đen", "mau den" -> "màu đen" (chống sửa thành "mau đến")
        def _fix_color(m: re.Match) -> str:
            cue = m.group(1).lower()
            color_word = m.group(2).lower()
            color_map = {
                "den": "đen", "đen": "đen",
                "trang": "trắng", "trắng": "trắng",
                "do": "đỏ", "đỏ": "đỏ",
                "xanh": "xanh",
                "hong": "hồng", "hồng": "hồng",
                "vang": "vàng", "vàng": "vàng",
            }
            std_color = color_map.get(color_word, color_word)
            if cue in {"mau", "màu"}:
                std = f"màu {std_color}"
            else:
                std = f"{cue} màu {std_color}"
            applied.append((m.group(0), std))
            return std

        out = re.sub(
            r"(?i)\b(con|còn|mau|màu)\s+(?:mau|màu)?\s*(den|đen|trang|trắng|do|đỏ|xanh|hong|hồng|vang|vàng)\b",
            _fix_color,
            out,
        )

        # 4. Xử lý viết tắt Telesale trong ngữ cảnh bán hàng
        # "bh" trong "co bh ko" -> "bảo hành" (tránh thành "bao giờ")
        out_bh = re.sub(r"(?i)\b(có|co)\s+bh\s+(không|k|ko|khum)\b", r"\1 bảo hành \2", out)
        if out_bh != out:
            applied.append(("bh", "bảo hành"))
            out = out_bh

        # "tt" trong "trc khi tt" -> "thanh toán" (tránh thành "nhắn tin")
        out_tt = re.sub(r"(?i)\b(khi|để|k|ko)?\s*tt\s+(k|ko|không|ạ)?\b", lambda m: m.group(0).replace("tt", "thanh toán").replace("TT", "thanh toán"), out)
        if out_tt != out:
            applied.append(("tt", "thanh toán"))
            out = out_tt

        # "sp" -> "sản phẩm" (an all-caps token such as "SP" or "DC inverter" is a code, kept as is)
        out_sp = re.sub(r"(?i)\bsp\b", lambda m: m.group(0) if m.group(0).isupper() else "sản phẩm", out)
        if out_sp != out:
            applied.append(("sp", "sản phẩm"))
            out = out_sp

        # "cod" -> "COD"
        out_cod = re.sub(r"(?i)\bcod\b", "COD", out)
        if out_cod != out:
            applied.append(("cod", "COD"))
            out = out_cod

        # "ib" -> "inbox"
        out_ib = re.sub(r"(?i)\bib\b", lambda m: m.group(0) if m.group(0).isupper() else "inbox", out)
        if out_ib != out:
            applied.append(("ib", "inbox"))
            out = out_ib

        # "dc" / "đc" -> "được"
        out_dc = re.sub(r"(?i)\b(dc|đc)\b", lambda m: m.group(0) if m.group(0).isupper() else "được", out)
        if out_dc != out:
            applied.append(("dc", "được"))
            out = out_dc

        # "gia" trước số tiền hoặc ngữ cảnh giá cả -> "giá"
        out = re.sub(r"(?i)\bgia\s+(\d+|bao\s*nhiêu|bnhiu|nhiêu|nhiu|tốt|t\s*o\s*t|rẻ|re)\b", r"giá \1", out)
        out = re.sub(r"(?i)\b(báo|xin|hỏi|cho|fix|bớt|giảm|giam)\s+gia\b", r"\1 giá", out)
        out = re.sub(r"(?i)\bgia\s+(cả|tiền|sp|sản phẩm)\b", r"giá \1", out)

        # Xưng hô và chào hỏi telesale
        out = re.sub(r"(?i)\bc\s+oi\b", "chị ơi", out)
        out = re.sub(r"(?i)\be\s+oi\b", "em ơi", out)
        out = re.sub(r"(?i)\ba\s+oi\b", "anh ơi", out)
        out = re.sub(r"(?i)\bshop\s+oi\b", "shop ơi", out)
        out = re.sub(r"(?i)\bad\s+oi\b", "ad ơi", out)

        # Cụm từ thương mại điện tử phổ biến
        out = re.sub(r"(?i)\btu\s+van\b", "tư vấn", out)
        out = re.sub(r"(?i)\bdat\s+hang\b", "đặt hàng", out)
        out = re.sub(r"(?i)\bchot\s+don\b", "chốt đơn", out)
        out = re.sub(r"(?i)\bxem\s+hang\b", "xem hàng", out)
        out = re.sub(r"(?i)\bcon\s+hang\b", "còn hàng", out)
        out = re.sub(r"(?i)\bcan\s+gap\b", "cần gấp", out)
        out = re.sub(r"(?i)\btrc\s+khi\b", "trước khi", out)
        out = re.sub(r"(?i)\bchua\s+thay\b", "chưa thấy", out)
        out = re.sub(r"(?i)\bk\s+biet\b", "không biết", out)
        out = re.sub(r"(?i)\bcheck\s+dum\b", "check giùm", out)
        out = re.sub(r"(?i)\bdum\b", "giùm", out)
        out = re.sub(r"(?i)\bbnhiu\b", "bao nhiêu", out)
        out = re.sub(r"(?i)\bvs\b", "với", out)
        out = re.sub(r"(?i)\bmk\s+(muon|muốn|can|cần|thay|thấy|hoi|hỏi)\b", r"mình \1", out)
        out = re.sub(r"(?i)\bgiup\s+mk\b", "giúp mình", out)

        # "k" / "ko" / "khum" -> "không" (do not replace if preceded by digits or number words like 500k, hai trăm k)
        out_k = re.sub(
            r"(?i)(?<!\d)(?<!chín)(?<!tám)(?<!bảy)(?<!sáu)(?<!lăm)(?<!năm)(?<!bốn)(?<!tư)(?<!ba)(?<!hai)(?<!mốt)(?<!một)(?<!không)(?<!trăm)(?<!mươi)(?<!mười)\s*\b(k|ko|khum)\b",
            " không",
            out,
        )
        if out_k != out:
            applied.append(("k", "không"))
            out = re.sub(r"\s+", " ", out_k).strip()

        return DomainCorrectionResult(text=out, corrections_applied=tuple(applied))
