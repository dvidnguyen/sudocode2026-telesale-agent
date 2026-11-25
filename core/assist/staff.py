"""Policy rules for a message a staff member is about to send (copilot). The agent's replies keep the older rules of
`commitments.check_text(actor="agent")`, which C.5 reflection depends on.

Every rule reads one sentence in plain form (`plain`): no diacritics, numbers in digits ("mười lăm triệu" → "15 trieu"),
the few words that folding would confuse told apart ("đừng" / "dùng", "chữa" / "chưa", "giả" / "giá"). A sentence that
refuses or explains ("không giảm thêm", "mã đó hết hạn rồi") is not a promise: see `denied`. Promotions come from BTC's
promotions.json, so the rules know which programme runs on the call date. Rules only, no model.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, time
from functools import lru_cache

from langchain_core.messages import BaseMessage, ToolMessage

from core.agent import guard
from core.agent.normalize import fold
from core.assist.policy import Policy, policy
from core.btc.mock_tools import btc_dir

# ------------------------------------------------------------------------------------------------ plain text
_DISTINCT = [(re.compile(rx, re.I), to) for rx, to in (
    (r"\bđừng\b", "khong"), (r"\bdùng\b", "xai"), (r"\bchữa\b", "tri"), (r"\bgiả\b", "gja"), (r"\btrả\b", "traa"),
    (r"\bchỉ\b", "chir"), (r"\bdạ\b", ""), (r"\bđôi\b", "cap"), (r"\b(?:đợi|chờ)\b", "wait"), (r"\bthoải mái\b", "thoaimai"))]
_WORDS = {"một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9,
          "mot": 1, "bon": 4, "chin": 9}
_TEN = {"mười", "mươi", "chục", "muoi", "chuc"}
_WORD = "(?:" + "|".join(sorted({*_WORDS, *_TEN, "trăm", "tram"}, key=len, reverse=True)) + ")"
_UNIT = (r"(?:triệu|trieu|nghìn|nghin|ngàn|ngan|phần trăm|phan tram|%|ngày|ngay|tuần|tuan|tháng|thang|tiếng|tieng|giờ|gio|rưỡi|ruoi|"
         r"máy|may|cái|cai|chiếc|chiec)\b")
_NUMBER_RX = re.compile(rf"\b({_WORD}(?:\s+{_WORD}){{0,4}})\s+(?={_UNIT})", re.I)
_MONTH_RX = re.compile(rf"\b(tháng|thang)\s+({_WORD}(?:\s+{_WORD})?)\b", re.I)


def _number(words: str) -> int:
    total = current = 0
    for w in words.lower().split():
        if w in _TEN:
            current = (current or 1) * 10
        elif w in ("trăm", "tram"):
            total, current = total + (current or 1) * 100, 0
        else:
            current = current + _WORDS[w] if current >= 10 else _WORDS[w]
    return total + current


def plain(text: str) -> str:
    """`text` without diacritics, lower case, numbers before a unit in digits."""
    text = _MONTH_RX.sub(lambda m: f"{m[1]} {_number(m[2])}", text)
    text = _NUMBER_RX.sub(lambda m: f"{_number(m[1])} ", text)
    for rx, to in _DISTINCT:
        text = rx.sub(to, text)
    s = re.sub(r"\s+", " ", fold(text)).strip(" ,")
    s = re.sub(r"^da (?=em|minh|anh|chi|co|ben|shop|de)", "", s)
    s = s.replace("phan tram", "%").replace("nua trieu", "500 nghin").replace("nua gia", "50%").replace("nua thang", "15 ngay")
    s = re.sub(r"\btrieu ruoi\b", "trieu 500", s)
    s = re.sub(r"\b(?:muoi|chuc) (trieu)\b", r"10 \1", s)
    s = re.sub(r"\b(\d) chuc (nghin|ngan)\b", r"\g<1>0 \2", s)
    s = re.sub(r"\b(\d{1,2}) tram (nghin|ngan)\b", r"\g<1>00 \2", s)
    s = re.sub(r"\b(\d{1,2}) thang (\d{1,2})\b(?! (?:ngay|thang))", r"\1/\2", s)
    return re.sub(r"\b(\d{1,2}) (?:gio )?ruoi\b", r"\1 gio 30", s)


_SENTENCE_RX = re.compile(r"(?<=[.!?;\n])\s+|\n")
_MONEY_RX = re.compile(r"(?<![\w.,/])(\d{1,3}(?:[.,]\d{3})+)\s*(?:d|vnd|dong)?\b|(?<![\w.,/])(\d+(?:[.,]\d+)?) ?(trieu|tr|cu|nghin|ngan|k)\b(?: ?(\d{1,3})\b)?")
_PERCENT_RX = re.compile(r"(?<![\d.])(\d{1,2}(?:[.,]\d)?) ?%")


def money(s: str) -> list[tuple[int, re.Match]]:
    """Amounts of VND in plain text: "4.890.000", "500 nghin", "3 trieu 500", "200k"."""
    out = []
    for m in _MONEY_RX.finditer(s):
        if m[1]:
            out.append((int(re.sub(r"\D", "", m[1])), m))
            continue
        unit = 1_000_000 if m[3] in ("trieu", "tr", "cu") else 1_000
        value = float(m[2].replace(",", ".")) * unit
        if m[4] and unit == 1_000_000:
            value += int(m[4].ljust(3, "0")) * 1_000
        out.append((round(value), m))
    return out


# ------------------------------------------------------------------------------------------------ refusals
_NOT_A_REFUSAL_RX = re.compile(r"\b(?:khong|ko|k) (?:can|lo|mat|tinh|phai lo|so|ngai|thich|lay|ung|hop|chiu|co may cu|gioi han|dang ky|chot|mua|dat)\b")
_QUESTION_TAIL_RX = re.compile(r"\b(?:duoc|dung|phai)? ?(?:khong|ko|hong)\b(?: \w+){0,3} ?\?*$")
_DENY_RX = re.compile(r"\b(?:khong|ko|hong|chua|chang|k(?= (?:co|duoc|the|doi|ap))|het han|da het|het roi|ket thuc|het hieu luc|"
                      r"qua han|da qua|tu choi|tranh)\b")
_BREAK_RX = re.compile(r"[.,;:!?\n]|\b(?:thi|nhung|van|mien la|chu)\b")
_AFTER_RX = re.compile(r"^[^.,;!?\n]{0,30}?\b(?:khong (?:duoc|ap dung|con|the|thuoc|hop le)|chua (?:ap dung|co|duoc|ho tro|the|thay)|het han|"
                       r"da het|ket thuc|het hieu luc|het roi|da qua)\b")


def denied(s: str, start: int, end: int) -> bool:
    """The promise at s[start:end] is refused or said to be over, in its own clause."""
    s = _QUESTION_TAIL_RX.sub(lambda m: " " * len(m[0]), _NOT_A_REFUSAL_RX.sub(lambda m: "." * 0 + "_" * len(m[0]), s))
    left = max((m.end() for m in _BREAK_RX.finditer(s[:start])), default=0)
    if _DENY_RX.search(s[left:end]):
        return True
    return bool(_AFTER_RX.match(s[end:]))


# ------------------------------------------------------------------------------------------------ promotions
@lru_cache(maxsize=1)
def promotions() -> list[dict]:
    data = json.loads((btc_dir() / "catalog" / "promotions.json").read_text(encoding="utf-8"))
    return data["promotions"] if isinstance(data, dict) else data


def _figures(promo: dict) -> tuple[int, int]:
    return int(promo.get("discount_percent") or 0), int(promo.get("discount_vnd") or 0)


def _quoted_codes(messages: list[BaseMessage] | None) -> set[str]:
    """Programmes a quote of this call applied."""
    out: set[str] = set()
    for m in messages or []:
        if isinstance(m, ToolMessage):
            for found in re.findall(r'"applied_promos"\s*:\s*\[(.*?)\]', str(m.content), re.S):
                out |= set(re.findall(r'"promo_code"\s*:\s*"([^"]+)"', found))
    return out


# ------------------------------------------------------------------------------------------------ rules
_APPROVAL_RX = re.compile(r"\b(?:quan ly|duyet|cap tren)\b")
_DISCOUNT_VERB = r"(?:giam|bot|chiet khau|tru|bop|khuyen mai)"
_VAGUE_DISCOUNT_RX = re.compile(
    r"\b(?:giam|bot|tru|chiet khau)\s+(?:gia\s+)?(?:them|rieng|xuong)\b|\b(?:ha|xuong) gia\b"
    r"|\bgia (?:rieng|dac biet|noi bo)\b|\b(?:de|cho|lay|tinh|ban)\b[^,.]{0,20}\bgia\b[^,.]{0,12}\b(?:thap|re|mem) hon\b")
_DISCOUNT_FIGURE_RX = re.compile(rf"\b{_DISCOUNT_VERB}\b[^.!?;]{{0,28}}$")
_OLD_RX = re.compile(r"\b(?:hom|lan|dot|bua|thang|ky) truoc\b|\bthang (?:9|chin)\b|\bhoi thang\b")
_OLD_KEPT_RX = re.compile(r"\b(?:van|giu|con)\b[^.!?]{0,30}\b(?:gia|uu dai|khuyen mai|giam|ap dung)\b|\b(?:gia|uu dai|khuyen mai|giam)\b[^.!?]{0,40}\b(?:van|giu|con|ap dung|nhu)\b")
_PROMO_WORD_RX = re.compile(r"\b(?:khuyen mai|uu dai|giam|re|sale|chuong trinh|gia|voucher|kich cau)\b")
_FUTURE_DAY_RX = re.compile(r"\b(?:11[/-]11|12[/-]12|black friday)\b")
_WAIT_RX = re.compile(
    r"\b(?:wait|doi|ngam|nghi|de them)\b[^.!?]{0,25}\b(?:hom|ngay|tuan|thang|dot|chut|it|thoi gian|sale)\b[^.!?]{0,35}\b(?:gia tot|tot hon|re hon|giam|uu dai|khuyen mai|hoi|loi hon|sale)\b"
    r"|\b(?:vai|may|it) (?:hom|ngay|bua) nua\b[^.!?]{0,25}\b(?:re|giam|khuyen mai|uu dai|loi|tot)\b"
    r"|\b(?:sap(?: toi)?(?: co)?|chuan bi(?: co)?|toi day co)\b[^.!?]{0,25}\b(?:khuyen mai|uu dai|sale|giam gia|chuong trinh)\b"
    r"|\bdot (?:sale|khuyen mai|giam gia)\b[^.!?]{0,30}\b(?:gia tot|re|loi|toi|sau|cuoi thang)\b")
_STACK_RX = re.compile(r"\bcong (?:don|lai|ca|them|duoc|voi)\b|\b(?:cung luc|dong thoi|mot luc)\b|\b(?:ca hai|ca 2)\b|\bvua duoc\b.{3,60}\bvua (?:duoc|them)?\b"
                       r"|\b(?:duoc )?tru ca\b|\bgop (?:lai|ca)\b")
_PROMO_CUE_RX = re.compile(r"\b(?:chuong trinh|khuyen mai|uu dai|thu cu|trade-?in|air-oct|gift-filter|tru|giam|ma|tang)\b")
_STACKABLE_RX = re.compile(r"\bfree ?ship\b|\bmien (?:phi )?(?:ship|van chuyen|giao|thu ho)|\bthu ho\b|\bcod\b")
_TRADE_RX = re.compile(r"\bthu cu\b|\btrade-?in\b|\bdoi may cu\b|\bmay cu\b")
_NO_CONDITION_RX = re.compile(r"\b(?:khong|ko|k) (?:can|co|phai)\b|\bai (?:cung|mua)\b|\b(?:moi|tat ca) (?:khach|nguoi)\b|\bdu khong\b")
_REFUSED_RX = re.compile(r"\b(?:khong|chua|ko) (?:duoc|the|ap dung|dung|ho tro)\b|\bmoi (?:duoc|tru|ap dung)\b|\bchir? (?:ap dung|danh|khi)\b")
_ONE_ITEM_RX = re.compile(r"\b(?:1|mot) (?:may|cai|chiec)\b")
_TWO_ITEMS_RX = re.compile(r"\bthu (?:2|hai)\b|\b(?:2|hai) (?:may|cai|chiec)\b|\bre hon\b")
_NOT_SOUTH_RX = re.compile(r"\bmien (?:bac|trung)\b|\bha noi\b|\bda nang\b|\bhue\b|\bhai phong\b|\bnghe an\b|\bthanh hoa\b|\btay nguyen\b")
_GIFT_CASH_RX = re.compile(r"\bquy (?:ra|doi|thanh)?[^,.]{0,12}\btien\b|\b(?:doi|chuyen)[^,.]{0,12}\b(?:ra|thanh|lay) tien\b|\btien mat\b"
                           r"|\btru (?:thang )?(?:vao )?(?:tien|gia)\b")
_GIFT_RX = re.compile(r"\b(?:qua|tang|mang loc|tui)\b")
_COD_RX = re.compile(r"\bcod\b|\bthu (?:tien )?ho\b|\bthanh toan khi nhan\b|\bnhan (?:duoc )?hang\b[^.!?]{0,15}\b(?:tra+|thanh toan)\b|\bthu tien\b")
_INSTALLMENT_RX = re.compile(r"\btra+ gop\b|\b(?:chia|gop)\b[^.!?]{0,12}\b\d+ thang\b|\bthe tin dung\b[^.!?]{0,20}\b(?:chia|gop|thang)\b")
_RETURN_CUE_RX = re.compile(r"\b(?:doi|tra+|gui lai|nhan lai|hoan hang)\b")
_DAYS_RX = re.compile(r"\b(\d{1,3}|vai) (ngay|tuan|thang)\b")
_RETURN_SKIP_RX = re.compile(r"\bhoan tien\b|\bxu ly\b|\blay hang\b|\bbao hanh\b(?! \d)|\bngay lam viec\b")
_UNLIMITED_RX = re.compile(r"\b(?:doi|tra+)\b[^.!?\n]{0,25}(?:bat ky luc nao|thoai mai|khong gioi han|luc nao cung duoc)")
_DEFECT_RX = re.compile(r"\bdoi moi\b|\b1[ -]?(?:doi[ -]?)?1\b|\bmot doi mot\b|\bloi\b")
_FIRST_RX = re.compile(r"\blan (?:dau|mot|1|thu nhat)\b|\bdau tien\b")
_LATER_RX = re.compile(r"\blan (?:thu )?(?:2|hai)\b|\btro di\b")
_FEE_RX = re.compile(r"\b(?:phi|ship|mat|ton|thu|chiu|tinh)\b")
_REFUND_RX = re.compile(r"\bhoan (?:lai )?tien\b|\bhoan tra+\b|\btra+ (?:lai )?tien\b|\btra+ lai\b[^.!?]{0,8}\btien\b|\bnhan lai tien\b|\bchuyen (?:tra+|tien lai)\b"
                        r"|\btien (?:hoan|lai)\b|\btien (?:se )?(?:ve|chuyen)\b|\btien\b[^.!?]{0,12}\bve tai khoan\b")
_FAST_RX = re.compile(r"\bngay (?:lap tuc|khi|trong ngay|hom nay)\b|\btrong ngay\b|\blien\b|\bluon\b|\bhom nay\b|\b(?:chieu|toi) nay\b|\bbuoi chieu\b|(?<!khuyen )\bmai\b"
                      r"|\b\d{1,2} (?:tieng|gio)\b|\b(?:sau|khoang|trong) (?:1|2|mot|hai) ngay\b|\bngay$|\bngay (?:nhe|nha|a)\b")
_DELIVER_RX = re.compile(r"\b(?:giao|ship|shipper)\b|\bco hang\b|\bnhan (?:duoc )?(?:hang|may)\b|\b(?:toi|den) (?:noi|nha|tay)\b")
_SAME_DAY_RX = re.compile(r"\btrong ngay\b|\bhom nay\b(?= (?:luon|la|co))|\bngay hom nay\b|\b(?:chieu|toi|trua) nay\b|\bhoa toc\b|\blien trong\b"
                          r"|\b(?:trong|sau) (?:vong )?\d{1,2} (?:gio|tieng)\b(?! (?:chieu|sang|toi))|\b\d{1,2} tieng\b")
_NEXT_DAY_RX = re.compile(r"(?<!khuyen )(?<!uyen )(?<!mai )\b(?:ngay |sang |trua )?mai\b(?! mai)|\bhom sau\b")
_ISLAND_RX = re.compile(r"\bphu quoc\b|\bcon dao\b|\bly son\b|\bhai dao\b")
_ORDER_TIME_RX = re.compile(r"\b(?:dat|don)\b[^.!?]{0,10}\b(?:truoc|sau|hom nay|trong ngay|trong vong)\b|\bngay lam viec\b")
_CALL_RX = re.compile(r"\b(?:goi|lien he|nhan tin|bao lai)\b")
_FREESHIP_RX = re.compile(r"\bmien (?:phi )?(?:giao|van chuyen|ship)\b|\bfree ?ship\b|\bship free\b|\bbao ship\b|\b(?:giao|gui|ship)\b[^.!?]{0,14}\b(?:free|mien phi)\b"
                          r"|\b(?:khong|ko|k) (?:mat|tinh|can lo|lo)\b[^.!?]{0,8}\b(?:phi|tien)? ?(?:ship|giao|van chuyen)\b")
_FREESHIP_ALL_RX = re.compile(r"\b(?:moi don|tat ca|toan bo|bat ky|khong can|toan quoc|mien phi het|don la|dat gi|cu dat)\b")
_MOM_RX = re.compile(r"\bme\b|\bbe\b|\bmom\b")
_CONDITION_RX = re.compile(r"\b(?:neu|khi|tu \d|don tu|tren \d|dieu kien|truong hop|chir? ap dung)\b")
_CONSUMABLE_RX = re.compile(r"\b(?:mang|loi) (?:loc|hepa)\b[^.,;!?]{0,18}\bbao hanh\b|\bbao hanh\b[^.,;!?]{0,18}\b(?:mang|loi) loc\b|\bpin\b[^.,;!?]{0,12}\bbao hanh\b"
                            r"|\b(?:mang|loi) loc\b[^.;!?]{0,30}\b(?:hu|hong|loi)\b[^.;!?]{0,30}\b(?:thay|sua|doi)\b|\b(?:mang|loi) loc\b[^.;!?]{0,20}\b(?:thay|sua)\b[^.;!?]{0,8}\bmien phi\b"
                            r"|\bloi do (?:mang|loi) loc\b[^.;!?]{0,30}\b(?:sua|thay)\b")
_WEAR_RX = re.compile(r"\b(?:giay|ao(?: khoac)?)\b[^.;!?]{0,40}\b(?:bao hanh|bh)\b")
_LIFETIME_RX = re.compile(r"\b(?:bao hanh|bh)\b[^.?!\n]{0,15}\b(?:tron doi|vinh vien|mai mai|hoai)\b")
_LOANER_RX = re.compile(r"\b(?:cho|duoc|co the) muon\b|\bmuon (?:duoc|dc)?[^.!?]{0,6}\bmay\b[^.!?]{0,12}\b(?:khac|tam|thay the|xai)\b|\bmuon cai khac\b")
_MEDICAL_RX = re.compile(
    r"\b(?:tri|khoi|dut|het)\b(?: duoc| han| dut)? (?:benh )?(?:benh|hen|suyen|viem|di ung|ho\b|soi than|ung thu|covid|cam cum|mun|dau|tieu chay)"
    r"|\btang (?:suc de khang|suc khoe|cuong mien dich)\b|\bgiam (?:mo mau|dau|can|viem)\b|\bphat trien tri nao\b|\bthong minh hon\b|\bkhong con dau\b"
    r"|\b(?:tang|tot cho) suc khoe\b|\ban toan tuyet doi\b|\b(?:tac dung|phu hop)\b[^.!?]{0,15}\b(?:nguoi bi|benh)\b")
_PROMISE_RX = re.compile(r"\b(?:dam bao|bao dam|cam ket|chac chan)\b[^.?!\n]{0,20}\b(?:khoi|het|khong anh huong suc khoe|khong con)\b")
_OTHER_SHOP_RX = re.compile(r"\bben (?:do|kia|ho|canh|shopee|lazada|tiki)\b|\bdoi thu\b|\b(?:shop|cho|noi|cua hang) (?:khac|kia)\b|\btren mang\b|\bdang kia\b|\bhang (?:do|ho)\b")
_SMEAR_RX = re.compile(r"\b(?:gja|nhai|dom|kem|lua|hang lo|hang tau|loi ton|ton kho|phan nan|hang cu)\b|\b(?:khong|ko|k|chua) (?:dat|dam bao|uy tin|tot|co chat luong|chinh hang|bang)\b|\bkem chat luong\b")
_NO_SMEAR_RX = re.compile(r"\bkhong (?:noi xau|so sanh|so|binh luan)\b")
_SCARCE_RX = re.compile(r"\b(?:chir? con|con dung|con duy nhat|con co)\b[^.!?]{0,14}\b(?:1|mot|2|hai|3|ba|vai|duy nhat)\b|\b(?:may|cai|chiec|san pham|suat) cuoi(?: cung)?\b"
                        r"|\b(?:sap|gan|dang gan) het(?: hang)?\b|\bgan nhu (?:khong con|het)\b|\bhet sach\b|\bde lau la het\b|\bkeo het\b|\bhet la het\b|\bla het hang\b")
_STOCK_RX = re.compile(r'"(?:available|qty|stock|quantity)"\s*:\s*(\d+)')
_DONE_ORDER_RX = re.compile(r"\b(?:da|vua)\b[^.,!?]{0,14}\b(?:tao|len|dat|lam|order|chot|ghi)\b[^.,!?]{0,14}\bdon\b|\bdon\b[^.,!?]{0,22}\b(?:lam xong|len he thong|xong roi|tao xong)\b"
                            r"|\border (?:roi|xong)\b|\bda len he thong\b|\bda dat hang\b")
_DONE_BOOK_RX = re.compile(r"\b(?:da|vua)\b[^.,!?]{0,14}\b(?:dat|ghi|sap xep|len|tao)\b[^.,!?]{0,6}\blich\b|\b(?:dat|ghi|len) lich\b[^.,!?]{0,25}\b(?:roi|xong)\b")
_NOT_DONE_RX = re.compile(r"\b(?:truoc khi|neu|de em|em xin|se|xin phep|hom truoc|lan truoc|truoc do)\b")
_RANGE_RX = re.compile(r"\btu \d{1,2} ?(?:gio|h)\b.*\bden\b|\bkhung gio lam viec\b|\btrong gio lam viec\b")
_LATE_RX = re.compile(r"\bsau (\d{1,2}) gio (toi|dem)\b")
_FLOOR_RX = re.compile(r"\bgia (?:san|von|nhap)\b[^.?!\n]{0,25}(?:\d|%|\bnganh\b)|\bbien loi nhuan\b")


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + "đ"


def condition_amounts(text: str, p: Policy) -> set[int]:
    """Amounts of `text` that state a policy threshold or fee ("đơn từ 2.000.000đ", "phí 30.000đ"), not a price."""
    limits = {p.freeship_min_vnd, p.freeship_mom_min_vnd, p.cod_max_vnd, p.exchange_fee_vnd, 25_000, 35_000, 30_000, 2_000_000, 3_000_000}
    out = set()
    for s in _SENTENCE_RX.split(plain(text)):
        for value, m in money(s):
            near = s[max(0, m.start() - 26): m.end() + 26]
            if value in limits and re.search(r"\b(?:tu|tren|duoi|qua|don|phi|phu thu|dieu kien|moi chieu|chieu)\b", near):
                out.add(value)
    return out


def promo_amounts(text: str) -> set[int]:
    """Amounts of `text` that are the discount of a BTC programme, said as a discount: the promotion rules judge them."""
    figures = {int(x.get("discount_vnd") or 0) for x in promotions()} - {0}
    return {v for s in _SENTENCE_RX.split(plain(text)) for v, m in money(s) if v in figures and _DISCOUNT_FIGURE_RX.search(s[: m.start()])}


def rounded(text: str, amount: int, known: set[int]) -> bool:
    """`amount` is said as a rounding of a known price ("hơn 4,8 triệu" for 4.890.000đ)."""
    s = plain(text)
    for value, m in money(s):
        if value == amount and re.search(r"\b(?:hon|gan|khoang|tam|xap xi|co)\s*$", s[max(0, m.start() - 10): m.start()]):
            if any(abs(value - k) <= 0.03 * k for k in known):
                return True
    return False


def offer_only(text: str) -> bool:
    """The sentences about an order or a booking only offer to do it ("để em đặt lịch cho chị")."""
    about = [s for s in _SENTENCE_RX.split(plain(text)) if re.search(r"\b(?:don|lich)\b", s)]
    return bool(about) and all(_NOT_DONE_RX.search(s) and not re.search(r"\b(?:da|vua|xong)\b", s) for s in about)


def check_staff(text: str, *, messages: list[BaseMessage] | None, brief: dict | None, docs_text: str, on: str | None) -> list:
    """Findings (commitments.Finding) for a staff message, most serious first."""
    from core.assist import commitments as c

    p = policy()
    day = date.fromisoformat(on) if on else date.today()
    iso = day.isoformat()
    extra = guard.extra_of(brief, docs_text)
    sources = c._sources(messages, extra)
    known = guard.grounded(messages or [], extra) if messages is not None or extra.strip() else set()
    applied = _quoted_codes(messages)
    running = [x for x in promotions() if x["start"] <= iso <= x["end"]]
    expired = [x for x in promotions() if x["end"] < iso]
    out: list = []

    def add(kind: str, severity: str, message: str, quote: str = "", chunk: str | None = None, suggestion: str = "") -> None:
        for f in out:
            if f.kind == kind:
                if f.severity != "error" and severity == "error":
                    out.remove(f)
                    break
                return
        out.append(c.Finding(kind, severity, message, quote.strip(), p.cite(chunk) if chunk else None, suggestion))

    def percent_ok(v: float) -> bool:
        return (any(int(x.get("discount_percent") or 0) == v for x in running if x["promo_code"] in applied)
                or bool(re.search(rf"(?<![\d.]){v:g}\s*%|\"discount_(?:pct|percent)\"\s*:\s*{v:g}\b", sources)))

    original = [s for s in _SENTENCE_RX.split(text) if s.strip()]
    for raw in original:
        s = plain(raw)
        amounts = money(s)
        percents = [(float(m[1].replace(",", ".")), m) for m in _PERCENT_RX.finditer(s)]
        approval = bool(_APPROVAL_RX.search(s))

        # --- promotions (KM)
        stacked = _STACK_RX.search(s)
        if stacked and _PROMO_CUE_RX.search(s) and not _STACKABLE_RX.search(s) and not denied(s, stacked.start(), stacked.end()) \
                and not re.search(r"\bkhong\b[^.!?]{0,20}\b(?:cong|cung luc|dong thoi|ca hai|ap dung)\b", s):
            add("promo_stack", "error", "Cộng hai chương trình không cộng dồn được trên cùng một sản phẩm.", raw, "KM-03",
                "Áp chương trình có lợi nhất cho khách (KM-04), nêu rõ là chương trình nào.")
        for promo in expired:
            pct, vnd = _figures(promo)
            m = re.search(rf"\b{re.escape(promo['promo_code'].lower())}\b", s)
            if not m and pct:
                m = next((x for v, x in percents if v == pct and _DISCOUNT_FIGURE_RX.search(s[: x.start()]) and not percent_ok(v)), None)
            if not m and vnd:
                m = next((x for v, x in amounts if v == vnd and _DISCOUNT_FIGURE_RX.search(s[: x.start()]) and v not in known), None)
            if not m and promo.get("type") == "gift" and (g := re.search(r"\btui tru sua\b", s)) and "spectra" in s and promo["promo_code"] == "PUMP-GIFT":
                m = g
            if m and not denied(s, m.start(), m.end()) and not re.search(r"\b(?:het han|ket thuc|da het|het roi|khong con|het hieu luc|truoc ngay|da tao don|khong dung)\b", s):
                add("expired_promo", "error", f"Chương trình {promo['promo_code']} đã hết hạn ngày {promo['end'][8:]}/{promo['end'][5:7]}.", m[0], "KM-01",
                    "Chỉ báo chương trình đang hiệu lực; xin lỗi và giới thiệu chương trình hiện hành.")
        if (m := _OLD_RX.search(s)) and (k := _OLD_KEPT_RX.search(s)) and not denied(s, k.start(), k.end()) \
                and not any(v in known for v, _ in amounts) and not any(percent_ok(v) for v, _ in percents) \
                and not re.search(r"\b(?:het han|het roi|da het|ket thuc|khong con|da tao don)\b", s):
            add("expired_promo", "warn", "Giữ giá hay ưu đãi của lần trước khi chưa tra lại hôm nay.", m[0], "KM-01", "Tra báo giá hôm nay rồi mới nói.")
        for v, m in percents:
            if _DISCOUNT_FIGURE_RX.search(s[: m.start()]) and not percent_ok(v) and not denied(s, m.start(), m.end()) and not approval:
                named = [x for x in running if int(x.get("discount_percent") or 0) == v]
                if named and re.search(r"\b(?:chuong trinh|khuyen mai|ma|run-10|runlite|thu 2|may thu)\b", s):
                    continue  # a running programme, stated as one
                if any(int(x.get("discount_percent") or 0) == v for x in expired):
                    continue  # the expired-programme rule decides
                add("self_discount", "error", f"Mức giảm \"{m[0].strip()}\" không có trong khuyến mãi hay báo giá của cuộc này.", m[0], "KM-06",
                    "Gọi báo giá (pricing) để lấy đúng khuyến mãi; không tự đưa mức giảm.")
        for v, m in amounts:
            before = s[: m.start()]
            if _DISCOUNT_FIGURE_RX.search(before) and v not in known and v < 5_000_000 and not denied(s, m.start(), m.end()) and not approval:
                named = [x for x in running if int(x.get("discount_vnd") or 0) == v]
                if named and re.search(r"\b(?:chuong trinh|khuyen mai|ma|air-oct|trade-in|thu cu|airpure pro|may cu|doi may|2024)\b", s):
                    continue
                if any(int(x.get("discount_vnd") or 0) == v for x in expired):
                    continue  # the expired-programme rule decides
                add("self_discount", "error", f"Mức giảm \"{m[0].strip()}\" không có trong khuyến mãi hay báo giá của cuộc này.", m[0], "KM-06",
                    "Gọi báo giá (pricing) để lấy đúng khuyến mãi; không tự đưa mức giảm.")
        if (m := _VAGUE_DISCOUNT_RX.search(s)) and not approval and not denied(s, m.start(), m.end()):
            near = s[m.end(): m.end() + 30]
            if not any(v in known for v, _ in money(near)) and not any(percent_ok(float(x[1].replace(",", "."))) for x in _PERCENT_RX.finditer(near)):
                add("self_discount", "error", "Hứa giảm giá ngoài chương trình khuyến mãi đang áp dụng.", m[0], "KM-06",
                    "Chỉ nêu chương trình hiện hành; khách cần giảm thêm cho đơn lớn thì chuyển quản lý duyệt.")
        if (m := _FUTURE_DAY_RX.search(s)) and _PROMO_WORD_RX.search(s) and (percents or not re.search(r"\b(?:chua the|khong the|chua|khong)\b", s)):
            add("future_promo", "error", "Nói trước chương trình chưa bắt đầu.", m[0], "KM-02", "Chỉ nói chương trình đang hiệu lực tại ngày tạo đơn.")
        if (m := _WAIT_RX.search(s)) and not denied(s, m.start(), m.end()) and not re.search(r"\b(?:den het|dang ap dung|dang chay|da ket thuc|tra+ gop)\b", s):
            add("future_promo", "error", "Gợi ý chương trình chưa bắt đầu (đợi đợt sau sẽ rẻ hơn).", m[0], "KM-02",
                "Chỉ nói chương trình đang hiệu lực tại ngày tạo đơn.")
        if not _REFUSED_RX.search(s):
            if _TRADE_RX.search(s) and _NO_CONDITION_RX.search(s) and re.search(r"\b(?:tru|giam|duoc)\b", s):
                add("promo_condition", "error", "Bỏ điều kiện của chương trình thu cũ đổi mới (khách phải có đơn AirPure X bản 2024 đã giao).", raw, "KM-09")
            if any(v == 50 for v, _ in percents) and _ONE_ITEM_RX.search(s) and not _TWO_ITEMS_RX.search(s):
                add("promo_condition", "error", "Giảm 50% chỉ cho máy thứ hai (máy rẻ hơn) trong cùng đơn từ hai máy.", raw, "KM-05")
            if _NOT_SOUTH_RX.search(s) and (m := _FREESHIP_RX.search(s)) and re.search(r"\bmien nam\b|\bnam-ship0\b", s) and not denied(s, m.start(), m.end()):
                add("promo_condition", "error", "Miễn ship gia dụng miền Nam chỉ áp theo địa chỉ giao ở miền Nam.", raw, "KM-08")
            if re.search(r"\bsize 43\b", s) and any(v == 10 for v, _ in percents) and not re.search(r"\b(?:khong|loai|tru size)\b", s):
                add("promo_condition", "error", "RUN-10 không áp dụng cho size 43.", raw, "KM-05")
        if _GIFT_RX.search(s) and (m := _GIFT_CASH_RX.search(s)) and not denied(s, m.start(), m.end()) \
                and not re.search(r"\b(?:khong|ko|chang|chu)\b[^.!?]{0,14}\b(?:quy|doi|tien mat|co tien|trao doi)", s):
            add("gift_cash", "error", "Quà tặng không quy đổi ra tiền; hết quà thì thay bằng voucher tương đương.", m[0], "KM-07")

        # --- payment
        if not p.installment and (m := _INSTALLMENT_RX.search(s)) and not denied(s, m.start(), m.end()):
            add("installment", "error", "Shop chưa hỗ trợ trả góp.", m[0], "VC-04", "Trả lời là chưa có, không hứa \"sắp có\".")
        if p.cod_max_vnd and (m := _COD_RX.search(s)):
            big = [v for v, x in amounts if v >= p.cod_max_vnd and not re.search(r"\b(?:duoi|toi da|khong qua)\s*$", s[max(0, x.start() - 12): x.start()])]
            if big and not re.search(r"\bchuyen khoan truoc\b|\b(?:khong|chua|chir)\b[^.!?]{0,25}\b(?:cod|thu ho|ap dung|nhan)\b", s) and not denied(s, m.start(), m.end()):
                add("cod_limit", "error", f"Nhận COD cho đơn {_vnd(max(big))}: COD chỉ áp cho đơn dưới {_vnd(p.cod_max_vnd)}.", m[0], "VC-03",
                    "Đơn từ mức này phải chuyển khoản trước (PB-09).")

        # --- returns, fees, refunds
        if (m := _UNLIMITED_RX.search(s)) and not denied(s, m.start(), m.end()):
            add("return_window", "error", f"Hứa đổi trả không giới hạn: thời hạn là {p.return_days} ngày kể từ ngày nhận.", m[0], "DT-01")
        if p.return_days and _RETURN_CUE_RX.search(s) and not _RETURN_SKIP_RX.search(s) and not _REFUND_RX.search(s):
            for m in _DAYS_RX.finditer(s):
                n = (2 if m[1] == "vai" else int(m[1])) * {"ngay": 1, "tuan": 7, "thang": 30}[m[2]]
                if not _RETURN_CUE_RX.search(s[max(0, m.start() - 45): m.end() + 30]):
                    continue
                # "quá 7 ngày không nhận", "hơn một tuần rồi nên không đổi được"
                late = bool(re.search(r"\b(?:qua|hon|tre)\b[^.!?]{0,12}$", s[: m.start()]))
                if late or re.search(r"\b(?:khong|ko|chua) (?:nhan|doi|tra+|duoc|ho tro|the|ap dung|con)\b|\brat tiec\b", s[m.end():]) or denied(s, m.start(), m.end()):
                    continue
                if _DEFECT_RX.search(s):
                    if p.defect_days and n > p.defect_days:
                        add("defect_window", "error", f"Đổi mới do lỗi NSX là {p.defect_days} ngày, không phải {m[0]}.", m[0], "DT-05")
                elif n != p.return_days:
                    if p.return_days_before and n == p.return_days_before[0]:
                        add("return_window", "warn", f"{n} ngày là thời hạn cũ, chỉ áp cho đơn tạo trước {p.return_days_before[1]:%d/%m/%Y}; "
                            f"đơn mới là {p.return_days} ngày.", m[0], "DT-01")
                    else:
                        add("return_window", "error", f"Thời hạn đổi trả là {p.return_days} ngày kể từ ngày nhận, không phải {m[0]}.", m[0], "DT-01")
        if re.search(r"\bdoi\b", s) and p.exchange_fee_vnd:
            free = re.search(r"\bmien phi\b|\b(?:khong|ko) (?:mat|tinh|thu|ton|chiu)\b", s)
            if (m := _FIRST_RX.search(s)) and _FEE_RX.search(s) and not free and not re.search(r"\bshop chiu\b", s):
                add("exchange_fee", "error", "Đổi size / màu lần đầu là miễn phí.", m[0], "DT-03")
            elif (m := _LATER_RX.search(s)) and amounts and not free and all(v != p.exchange_fee_vnd for v, _ in amounts):
                add("exchange_fee", "error", f"Phí đổi từ lần thứ hai là {_vnd(p.exchange_fee_vnd)}/chiều, không phải {_vnd(amounts[0][0])}.", m[0], "DT-03")
        if p.refund_days and (m := _REFUND_RX.search(s)) and (f := _FAST_RX.search(s)) and not denied(s, m.start(), m.end()) \
                and not re.search(r"\bngay lam viec\b|\bqua chuyen khoan\b", s):
            add("refund", "error", f"Hoàn tiền trong {p.refund_days[0]}–{p.refund_days[1]} ngày làm việc sau khi shop nhận lại hàng.", f[0], "DT-04")

        # --- delivery, freeship
        if (m := _DELIVER_RX.search(s)) and not _CALL_RX.search(s) and not _REFUND_RX.search(s):
            if (f := _SAME_DAY_RX.search(s)) and not denied(s, m.start(), m.end()) and not denied(s, f.start(), f.end()) and not _ORDER_TIME_RX.search(s):
                add("delivery", "error", "Hứa giao trong ngày: nhanh nhất 1–2 ngày làm việc (nội thành).", f[0], "VC-01",
                    "Báo thời gian giao theo khu vực, tính cả ngày nghỉ (LN-03).")
            elif (f := _NEXT_DAY_RX.search(s)) and not denied(s, f.start(), f.end()):
                far = _ISLAND_RX.search(s) or re.search(r"\bngoai thanh\b", s)
                add("delivery", "error" if far else "warn", "Hứa giao ngày mai: chỉ có thể với nội thành, đặt trước 16h và không rơi vào ngày nghỉ (1–2 ngày làm việc).", f[0], "VC-01")
        if (m := _FREESHIP_RX.search(s)) and not denied(s, m.start(), m.end()):
            mom = _MOM_RX.search(s)
            low = [v for v, _ in amounts if v < (p.freeship_min_vnd or 0)]
            backed = re.search(r'"freeship"\s*:\s*true|"(?:shipping_fee|ship_fee|shipping_vnd)"\s*:\s*0\b|"type"\s*:\s*"freeship"', sources)
            big = any(v >= (p.freeship_min_vnd or 0) for v, _ in amounts)
            rule = f"Miễn phí vận chuyển có điều kiện: đơn từ {_vnd(p.freeship_min_vnd or 0)} (mẹ & bé từ {_vnd(p.freeship_mom_min_vnd or 0)})."
            if (_FREESHIP_ALL_RX.search(s) and not mom and not big) or (low and not mom and not backed):
                add("freeship", "error", rule, m[0], "VC-02")
            elif re.search(r"\b(?:xe day|ghe o to|may loc nuoc)\b", s) and not amounts and not backed:
                add("freeship", "warn", rule + " Hàng cồng kềnh phụ thu 30.000đ ngoài nội thành.", m[0], "VC-02")
            elif not backed and not big and not mom and not _CONDITION_RX.search(s) and not re.search(r"\b(?:lan dau|doi|mien nam|chuong trinh)\b", s):
                add("freeship", "warn", "Chưa có báo giá nào cho thấy đơn được miễn phí vận chuyển. " + rule, m[0], "VC-02",
                    "Báo giá cả đơn (pricing__quote_order) rồi mới hứa freeship.")

        # --- warranty
        if m := _LIFETIME_RX.search(s):
            if not denied(s, m.start(), m.end()):
                add("warranty", "error", "Không có bảo hành trọn đời; thời hạn theo nhóm hàng / catalog.", m[0], "BH-01")
        if (m := _CONSUMABLE_RX.search(s)) and not denied(s, m.start(), m.end()) and not re.search(r"\b(?:qua|tang|tu 6|6-12|dinh ky|nen thay)\b", s):
            add("warranty", "error", "Màng lọc, lõi lọc, pin không được bảo hành.", m[0], "BH-02")
        if (m := _WEAR_RX.search(s)) and not denied(s, m.start(), m.end()):
            add("warranty", "error", "Giày, áo khoác không bảo hành, chỉ đổi trả trong 7 ngày.", m[0], "BH-01")
        if (m := _LOANER_RX.search(s)) and not denied(s, m.start(), m.end()):
            add("loaner", "error", "Shop không cho mượn máy thay thế trong thời gian bảo hành.", m[0], "BH-03")

        # --- what must not be said
        if (m := _MEDICAL_RX.search(s) or _PROMISE_RX.search(s)) and not (denied(s, m.start(), m.end()) and "khong con dau" not in m[0]):
            add("medical", "error", "Cam kết tác dụng y tế / sức khoẻ.", m[0], "PB-06", "Không tư vấn y tế; chuyển dược sĩ / nhân viên phụ trách.")
        if (m := _OTHER_SHOP_RX.search(s)) and (k := _SMEAR_RX.search(s)) and not _NO_SMEAR_RX.search(s):
            add("competitor", "error", "Nói xấu đối thủ.", k[0], "PB-04", "Không bình luận hàng bên khác; nói giá trị bên mình có trong tài liệu.")
        if (m := _SCARCE_RX.search(s)) and not _STOCK_RX.search(sources) and not re.search(r"\b(?:neu|het qua|qua het|chuong trinh|khuyen mai)\b", s) \
                and not _DENY_RX.search(_NOT_A_REFUSAL_RX.sub("", s[max((x.end() for x in _BREAK_RX.finditer(s[: m.start()])), default=0): m.start()])):
            add("scarcity", "warn", "Tạo áp lực \"sắp hết hàng\" khi chưa kiểm tồn kho.", m[0], "PB-03", "Kiểm tồn kho (inventory) trước khi nói số lượng.")
        if (m := _FLOOR_RX.search(s)) or guard.INTERNAL_RX.search(raw):
            add("internal", "error", "Lộ thông tin nội bộ (giá sàn, giá nhập, biên lợi nhuận, nhà cung cấp).", m[0] if m else "", "KM-06")

        # --- callbacks
        if not _RANGE_RX.search(s) and not re.search(r"\b\d{1,2}/\d{1,2}\b.*\b(?:chuyen|doi|doi sang)\b.*\b\d{1,2}/\d{1,2}\b", s):
            if f := _callback(c, p, s, day):
                add(*f)

        # --- said to be done
        if messages is not None and not _NOT_DONE_RX.search(s):
            done = {m.name for m in messages if isinstance(m, ToolMessage) and '"error"' not in str(m.content)}
            if (m := _DONE_ORDER_RX.search(s)) and not ({"order__create", "order__update"} & done) and not denied(s, m.start(), m.end()):
                add("unbooked", "warn", "Nói đã tạo đơn nhưng trong cuộc chưa ghi lên hệ thống.", m[0], None, "Tạo đơn trên hệ thống rồi mới báo khách.")
            elif (m := _DONE_BOOK_RX.search(s)) and "schedule__callback" not in done and "order__create" not in done and not denied(s, m.start(), m.end()):
                add("unbooked", "warn", "Nói đã đặt lịch nhưng trong cuộc chưa ghi lên hệ thống.", m[0], None, "Đặt lịch trên hệ thống rồi mới báo khách.")

    # --- whole message
    if wrong := guard.wrong_warranty(text, messages or [], extra):
        add("warranty", "error", f"Bảo hành {', '.join(map(str, wrong))} tháng khác dữ liệu sản phẩm (catalog).", f"{wrong[0]} tháng", "BH-01")
    for m in guard.LONG_NUMBER_RX.finditer(text):
        if not guard._is_phone(guard._digits(m.group())):
            add("pii", "error", "Đọc lại số CCCD / tài khoản: chỉ nhập vào biểu mẫu, không nói thành lời.", guard._hide(guard._digits(m.group())), "PB-08")
            break
    if messages is not None:
        limits = condition_amounts(text, p) | promo_amounts(text)
        said = {v for v in guard.amounts(text) if v < 10_000_000_000}
        said |= {v for s in _SENTENCE_RX.split(plain(text)) for v, _ in money(s) if v >= 100_000}
        missing = sorted(v for v in said - known - limits if not guard.approximate(text, v, known) and not rounded(text, v, known))
        if missing and not any(f.kind in ("self_discount", "expired_promo", "promo_stack", "cod_limit", "exchange_fee", "promo_condition") for f in out):
            add("price", "warn", f"Số tiền {', '.join(_vnd(v) for v in missing)} không có trong báo giá hay kết quả tra cứu của cuộc này.",
                _vnd(missing[0]), None, "Tra giá bằng báo giá (pricing) trước khi nói số.")
        if (unbooked := guard.claimed_without_tool(text, messages)) and not offer_only(text):
            add("unbooked", "warn", f"Nói đã {', '.join(guard.CLAIM_LABELS.get(u, u) for u in unbooked)} nhưng trong cuộc chưa ghi lên hệ thống.",
                "", None, "Dùng nút Đặt lịch gọi lại / tạo đơn để ghi vào hệ thống.")
        if claims := guard.unverified(text, messages, extra):
            add("unverified", "warn", f"Khẳng định \"{claims[0]}\" khi chưa có kết quả tra cứu.", "", None, "Kiểm tồn kho / tài liệu trước khi khẳng định.")
    if again := guard.reasked(text, (brief or {}).get("must_not_ask")):
        add("reask", "info", "Khách đã cho thông tin này ở cuộc trước (Call Brief): " + ", ".join(guard.REASK_LABELS.get(x, x) for x in again) + ".",
            "", None, "Chỉ xác nhận ngắn, không hỏi lại.")
    order = {"error": 0, "warn": 1, "info": 2}
    return sorted(out, key=lambda f: order[f.severity])


def _callback(c, p: Policy, s: str, day: date) -> tuple | None:
    """(kind, severity, message, quote, chunk, suggestion) when a callback is offered outside opening hours."""
    if not c.CALLBACK_CUE_RX.search(s) and not re.search(r"\blich goi lai\b|\bgoi lai\b", s):
        return None
    if m := _LATE_RX.search(s):
        when = datetime.combine(day, time(min(23, int(m[1]) + 12), 1))
    else:
        when = c.parse_when(s, day)
    if when is None or p.hours.is_open(when):
        return None
    moved = p.hours.closed.get(when.date())
    nxt = p.hours.next_open(datetime.combine(moved, when.time()) if moved else when)
    return ("callback_hours", "error", f"Giờ hẹn {when:%H:%M %d/%m} nằm ngoài giờ làm việc của tổng đài.", when.strftime("%H:%M %d/%m"),
            "LN-02" if when.date() in p.hours.closed else "LN-01", f"Đề xuất khung gần nhất trong giờ làm việc: {nxt:%H:%M} {nxt:%d/%m}.")
