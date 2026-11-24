"""Domain-aware initial prompt builder for PhoWhisper / Whisper ASR.

Builds concise, brand- and product-aware context prompts for telesale conversations
in Vietnamese with code-switching and English terminology.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

_LOGGER = logging.getLogger(__name__)

# Canonical brands seen in telesale catalog
DEFAULT_BRANDS: tuple[str, ...] = (
    "Xiaomi",
    "Panasonic",
    "AirPure",
    "Samsung",
    "Karofi",
    "Kangaroo",
    "Sunhouse",
    "Senko",
    "Lock&Lock",
    "Philips",
    "RunLite",
    "Urban Classic",
    "HikePro",
    "Windbreak",
    "Warmly",
    "Spectra",
    "Medela",
    "Joie",
    "Combi",
    "Fatz",
    "Moaz Bebe",
    "Pigeon",
    "Chicco",
    "Sunmum",
)

# Canonical product lines / models
DEFAULT_PRODUCTS: tuple[str, ...] = (
    "AirPure X",
    "AirPure Y",
    "AirPure Mini",
    "AirPure Pro",
    "Xiaomi Smart 4 Pro",
    "Xiaomi Smart 4 Lite",
    "Xiaomi Tower Fan",
    "Samsung AX40",
    "Panasonic F-409",
    "Senko TS16",
    "RunLite 2 Pro",
    "RunLite 1",
    "Spectra S1",
    "Medela Swing Maxi",
    "Joie Pact",
    "Combi Sugocal",
)

# Technical terms and e-commerce loanwords (English & codes)
DEFAULT_TECH_TERMS: tuple[str, ...] = (
    "Bluetooth",
    "Smart TV",
    "DC inverter",
    "inverter",
    "HEPA H13",
    "HEPA",
    "PM2.5",
    "OLED",
    "RO",
    "UF",
    "PPSU",
    "COD",
    "freeship",
    "voucher",
    "combo",
    "size",
    "app",
)

# Patterns that indicate PII or sensitive data to NEVER include in prompt
_PII_PATTERNS = [
    re.compile(r"(?:\+84|0)\d{9,10}\b"),  # Phone numbers
    re.compile(r"\b\d{9,12}\b"),  # Citizen ID / CCCD / Order IDs
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"),  # Email
    re.compile(r"\b(?:ngõ|ngách|hẻm|đường|phố|quận|huyện|phường|xã|tỉnh|thành phố)\b", re.IGNORECASE),  # Address cues
]


@dataclass(frozen=True)
class PromptBuilderConfig:
    enabled: bool = False
    strategy: str = "domain_aware"  # "domain_aware", "custom", "product_specific"
    custom_prompt: str = ""
    max_terms: int = 30
    max_tokens: int = 100
    include_brands: bool = True
    include_products: bool = True
    include_technical_terms: bool = True


class DomainPromptBuilder:
    """Builds clean, domain-specific initial prompts for Whisper ASR."""

    def __init__(
        self,
        config: PromptBuilderConfig | None = None,
        catalog_path: Path | str | None = None,
    ) -> None:
        self.config = config or PromptBuilderConfig()
        self._catalog_path = Path(catalog_path) if catalog_path else Path("BTC-Data-Vong1-TEAMS/catalog/products.json")
        self._brands: list[str] = list(DEFAULT_BRANDS)
        self._products: list[str] = list(DEFAULT_PRODUCTS)
        self._tech_terms: list[str] = list(DEFAULT_TECH_TERMS)
        self._load_catalog_terms()

    def _load_catalog_terms(self) -> None:
        """Enrich canonical terms from catalog if available."""
        if not self._catalog_path.exists():
            return
        try:
            raw = json.loads(self._catalog_path.read_text(encoding="utf-8"))
            prods = raw.get("products", [])
            for p in prods:
                brand = p.get("brand", "").strip()
                name = p.get("name", "").strip()
                if brand and brand not in self._brands and not self._is_pii(brand):
                    self._brands.append(brand)
                if name:
                    # Strip generic prefix like "Máy lọc không khí " to get clean model name
                    clean_name = re.sub(
                        r"^(?:Máy lọc không khí|Nồi chiên không dầu|Quạt đứng|Quạt tháp|Máy hút sữa|Xe đẩy|Bình sữa|Giày chạy bộ|Áo khoác gió)\s+",
                        "",
                        name,
                        flags=re.IGNORECASE,
                    ).strip()
                    target = clean_name if clean_name else name
                    if target not in self._products and not self._is_pii(target):
                        self._products.append(target)
        except Exception as exc:
            _LOGGER.warning("Could not parse catalog at %s: %s", self._catalog_path, exc)

    @staticmethod
    def _is_pii(text: str) -> bool:
        """Check if a string matches any PII pattern."""
        for pattern in _PII_PATTERNS:
            if pattern.search(text):
                return True
        return False

    @staticmethod
    def _deduplicate(terms: Sequence[str]) -> list[str]:
        """Deduplicate terms case-insensitively while preserving original casing and order."""
        seen: set[str] = set()
        deduped: list[str] = []
        for t in terms:
            clean = t.strip()
            if not clean:
                continue
            key = clean.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(clean)
        return deduped

    def get_terms(
        self,
        context_terms: Sequence[str] | None = None,
        max_terms: int | None = None,
    ) -> list[str]:
        """Collect prioritized, filtered, deduplicated domain terms."""
        limit = max_terms if max_terms is not None else self.config.max_terms
        pool: list[str] = []

        # 1. High priority: explicit context terms (e.g. current product or brand being discussed)
        if context_terms:
            for term in context_terms:
                if not self._is_pii(term):
                    pool.append(term)

        # 2. Key brands
        if self.config.include_brands:
            pool.extend(self._brands)

        # 3. Key product models
        if self.config.include_products:
            pool.extend(self._products)

        # 4. English tech terms and codes
        if self.config.include_technical_terms:
            pool.extend(self._tech_terms)

        # Deduplicate and cap
        deduped = self._deduplicate(pool)
        return deduped[:limit]

    def build_prompt(
        self,
        context_terms: Sequence[str] | None = None,
        custom_prompt: str | None = None,
    ) -> str:
        """Build the final prompt string according to configuration.

        Never raises an exception (safe fallback to empty string on error).
        """
        try:
            if not self.config.enabled:
                return ""

            # Strategy 1: custom prompt
            if self.config.strategy == "custom" or custom_prompt:
                candidate = (custom_prompt or self.config.custom_prompt).strip()
                if self._is_pii(candidate):
                    _LOGGER.warning("Custom prompt contains potential PII; suppressing.")
                    return ""
                return self._truncate(candidate, self.config.max_tokens)

            # Strategy 2: domain_aware or product_specific
            terms = self.get_terms(context_terms=context_terms)
            if not terms:
                return ""

            terms_str = ", ".join(terms)
            template = (
                f"Cuộc hội thoại tư vấn bán hàng telesale tiếng Việt. "
                f"Thuật ngữ và thương hiệu: {terms_str}."
            )
            return self._truncate(template, self.config.max_tokens)
        except Exception as exc:
            _LOGGER.warning("Error building initial prompt: %s. Falling back to empty prompt.", exc)
            return ""

    @staticmethod
    def _truncate(text: str, max_tokens: int) -> str:
        """Safely truncate text so it does not exceed estimated Whisper tokens.

        For Vietnamese + English mixed text, 1 token is roughly 3.5 characters.
        We cap by word boundary to avoid slicing in the middle of a token.
        """
        approx_max_chars = max(max_tokens * 4, 30)
        if len(text) <= approx_max_chars:
            return text
        truncated = text[:approx_max_chars]
        # Trim to last whole word / comma
        last_punct = max(truncated.rfind(","), truncated.rfind("."))
        if last_punct > 20:
            return truncated[:last_punct].strip() + "."
        last_space = truncated.rfind(" ")
        if last_space > 20:
            return truncated[:last_space].strip() + "..."
        return truncated.strip()
