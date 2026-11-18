from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Dict, List, Optional

from core.normalization.entity_matching.config import PhoneticMatchingConfig
from core.normalization.entity_matching.schemas import (
    AliasEntry,
    AliasStatus,
    CatalogEntity,
)

_LOGGER = logging.getLogger(__name__)


COMMON_PREFIXES = (
    "Máy lọc không khí ",
    "Máy lọc nước ",
    "Máy hút sữa ",
    "Máy hâm sữa ",
    "Quạt lửng ",
    "Quạt đứng ",
    "Bình sữa ",
    "Xe đẩy ",
)


class CatalogAliasManager:
    """Quản trị danh mục thực thể Catalog và hệ thống Alias Governance (VERIFIED, CANDIDATE, REJECTED)."""

    def __init__(self, config: Optional[PhoneticMatchingConfig] = None) -> None:
        self.config = config or PhoneticMatchingConfig.from_env()
        self.entities: Dict[str, CatalogEntity] = {}
        self._load_catalog()
        self._seed_experimental_candidates()
        self._load_verified_aliases_from_lexicon()

    def _load_catalog(self) -> None:
        catalog_path = self.config.catalog_path
        if not catalog_path.exists():
            _LOGGER.warning("Catalog path not found: %s", catalog_path)
            return

        try:
            with open(catalog_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            brands_map: Dict[str, str] = {}
            for prod in data.get("products", []):
                sku = prod.get("sku", "").strip()
                name = prod.get("name", "").strip()
                brand = prod.get("brand", "").strip()
                cat = prod.get("category", "").strip()
                if not sku or not name:
                    continue

                if brand and brand not in brands_map:
                    brands_map[brand] = cat

                # Tạo canonical name ngắn gọn (bỏ tiền tố chủng loại nếu có)
                canonical_name = name
                for pref in COMMON_PREFIXES:
                    if canonical_name.startswith(pref):
                        canonical_name = canonical_name[len(pref):].strip()
                        break

                aliases = [canonical_name]
                if name != canonical_name:
                    aliases.append(name)

                entity = CatalogEntity(
                    product_id=sku,
                    canonical_name=canonical_name,
                    brand=brand,
                    category=cat,
                    aliases=aliases,
                    alias_entries=[
                        AliasEntry(value=canonical_name, status=AliasStatus.VERIFIED, source="catalog_canonical")
                    ]
                )
                if name != canonical_name:
                    entity.alias_entries.append(
                        AliasEntry(value=name, status=AliasStatus.VERIFIED, source="catalog_full_name")
                    )
                self.entities[sku] = entity

            # Thêm thực thể thương hiệu (Brand entities)
            for brand, cat in brands_map.items():
                brand_id = f"BRAND-{brand.upper().replace(' ', '_')}"
                if brand_id not in self.entities:
                    self.entities[brand_id] = CatalogEntity(
                        product_id=brand_id,
                        canonical_name=brand,
                        brand=brand,
                        category=cat,
                        aliases=[brand],
                        alias_entries=[
                            AliasEntry(value=brand, status=AliasStatus.VERIFIED, source="catalog_brand")
                        ]
                    )
        except Exception as e:
            _LOGGER.error("Failed to load catalog products: %s", e)

    def _seed_experimental_candidates(self) -> None:
        """Thêm các candidate ASR thực nghiệm theo quy chuẩn quản trị Alias Governance."""
        candidates_to_seed = {
            "SKU-AP-X": [
                ("sao mi", AliasStatus.REJECTED, "different_brand_xiaomi"),
                ("e pi ích", AliasStatus.VERIFIED, "phonetic_experiment"),
                ("em bi ích", AliasStatus.CANDIDATE, "phonetic_experiment"),
                ("npx", AliasStatus.CANDIDATE, "phonetic_experiment"),
                ("biaz", AliasStatus.CANDIDATE, "phonetic_experiment"),
                ("fps", AliasStatus.REJECTED, "insufficient_evidence"),
            ],
            "BRAND-XIAOMI": [
                ("sao mi", AliasStatus.VERIFIED, "phonetic_experiment"),
                ("sau mi", AliasStatus.VERIFIED, "phonetic_experiment"),
                ("xao mi", AliasStatus.VERIFIED, "lexicon"),
            ],
            "BRAND-PANASONIC": [
                ("pan na sô ních", AliasStatus.VERIFIED, "phonetic_experiment"),
                ("pa na sô níc", AliasStatus.VERIFIED, "lexicon"),
            ],
            "SKU-XM-4P": [
                ("sao mi smart 4 pro", AliasStatus.VERIFIED, "phonetic_experiment"),
                ("sau mi smart 4 pro", AliasStatus.VERIFIED, "phonetic_experiment"),
                ("xao mi smart 4 pro", AliasStatus.VERIFIED, "lexicon"),
            ],
            "SKU-PAN-F409": [
                ("pa na sô níc ép 409", AliasStatus.VERIFIED, "lexicon"),
            ]
        }

        for sku, alias_list in candidates_to_seed.items():
            if sku in self.entities:
                ent = self.entities[sku]
                for val, status, source in alias_list:
                    found = False
                    for ae in ent.alias_entries:
                        if ae.value.lower() == val.lower():
                            ae.status = status
                            ae.source = source
                            found = True
                            break
                    if not found:
                        ent.aliases.append(val)
                        ent.alias_entries.append(
                            AliasEntry(
                                value=val,
                                status=status,
                                source=source,
                                confidence=0.8 if status == AliasStatus.CANDIDATE else 1.0,
                                created_at=time.strftime("%Y-%m-%d %H:%M:%S")
                            )
                        )

    def _load_verified_aliases_from_lexicon(self) -> None:
        lexicon_path = self.config.lexicon_path
        if not lexicon_path.exists():
            return

        try:
            with open(lexicon_path, "r", encoding="utf-8") as f:
                lex = json.load(f)
            itn_aliases = lex.get("itn_aliases", {})

            for alias, canonical in itn_aliases.items():
                c_norm = canonical.lower().strip()
                for sku, ent in self.entities.items():
                    ent_norm = ent.canonical_name.lower().strip()
                    if c_norm == ent_norm:
                        if alias not in ent.aliases:
                            ent.aliases.append(alias)
                            ent.alias_entries.append(
                                AliasEntry(
                                    value=alias,
                                    status=AliasStatus.VERIFIED,
                                    source="lexicon_itn_aliases",
                                    confidence=1.0,
                                    created_at=time.strftime("%Y-%m-%d %H:%M:%S")
                                )
                            )
        except Exception as e:
            _LOGGER.debug("Could not seed verified aliases from lexicon: %s", e)

    def get_all_entities(self) -> List[CatalogEntity]:
        return list(self.entities.values())

    def get_entity_by_id(self, product_id: str) -> Optional[CatalogEntity]:
        return self.entities.get(product_id)

