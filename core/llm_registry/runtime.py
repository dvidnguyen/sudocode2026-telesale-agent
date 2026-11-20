"""`RuntimeConfig`: which model each role uses, the judge modes and the switches. Env is the fallback."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from config.env import optional_env
from core.llm_registry.providers import PROVIDERS, has_key, status

ROLES = ("agent", "decider", "observer", "extractor")  # chat roles; `judge` is Jev
JUDGE_MODES = ("off", "shadow", "on")
RAG_CHOICES = ("sparse_colbert", "none")


@dataclass
class Role:
    provider: str
    model: str

    def label(self) -> str:
        return f"{self.provider}/{self.model}"


@dataclass
class JudgeRole:
    model: str
    verify: str
    approve: str


@dataclass
class Switches:
    memory_enabled: bool = True
    rag: str = "sparse_colbert"
    filler: bool = True


@dataclass
class RuntimeConfig:
    roles: dict[str, Role]
    judge: JudgeRole
    switches: Switches = field(default_factory=Switches)

    @classmethod
    def from_env(cls) -> RuntimeConfig:
        """What the harness does today with `.env` alone: one model for every chat role."""
        provider = optional_env("HARNESS_PROVIDER", "deepseek").strip().lower()
        model = status(provider)["default_model"] if provider in PROVIDERS else ""
        roles = {r: Role(provider, model) for r in ROLES}
        obs_provider = optional_env("HARNESS_OBSERVER_PROVIDER", "").strip().lower()
        if obs_provider in PROVIDERS:  # the observer labels the turn the metrics come from: another model than the agent
            roles["observer"] = Role(obs_provider, optional_env("HARNESS_OBSERVER_MODEL", "") or status(obs_provider)["default_model"])
        mode = optional_env("HARNESS_JUDGE", "off").lower()
        return cls(
            roles=roles,
            judge=JudgeRole(optional_env("TYPESAFE_MODEL", "jev-1.14.0"), optional_env("HARNESS_JUDGE_VERIFY", mode).lower(),
                            optional_env("HARNESS_JUDGE_APPROVE", mode).lower()),
            switches=Switches(memory_enabled=True, rag=optional_env("HARNESS_RAG", "sparse_colbert"),
                              filler=optional_env("HARNESS_FILLER", "1") != "0"),
        )

    @classmethod
    def from_dict(cls, d: dict) -> RuntimeConfig:
        base = cls.from_env()
        roles = {r: Role(**(d.get("roles") or {}).get(r, asdict(base.roles[r]))) for r in ROLES}
        j = {**asdict(base.judge), **((d.get("roles") or {}).get("judge") or {})}
        sw = {**asdict(base.switches), **(d.get("switches") or {})}
        return cls(roles=roles, judge=JudgeRole(**j), switches=Switches(**sw))

    def to_dict(self) -> dict:
        return {"roles": {**{r: asdict(v) for r, v in self.roles.items()}, "judge": asdict(self.judge)}, "switches": asdict(self.switches)}

    def model_label(self) -> str:
        return self.roles["agent"].label()

    def uses(self, provider: str, model: str) -> list[str]:
        """Roles that run on this model (so the catalog refuses to switch it off)."""
        used = [r for r, v in self.roles.items() if v.provider == provider and v.model == model]
        if provider == "typesafe" and self.judge.model == model and (self.judge.verify != "off" or self.judge.approve != "off"):
            used.append("judge")
        return used

    def problems(self, catalog: list[dict]) -> list[str]:
        """Why this config cannot be applied: unknown / disabled model, provider without a key, bad mode."""
        enabled = {(m["provider"], m["model"]): m for m in catalog if m["enabled"]}
        out = []
        for role, v in self.roles.items():
            if v.provider not in PROVIDERS or PROVIDERS[v.provider].kind != "chat":
                out.append(f"{role}: provider {v.provider!r} không dùng cho chat")
            elif (v.provider, v.model) not in enabled:
                out.append(f"{role}: {v.label()} chưa có trong danh mục hoặc đang tắt")
            elif not has_key(v.provider):
                out.append(f"{role}: provider {v.provider} chưa có key trong .env")
        if self.judge.verify not in JUDGE_MODES or self.judge.approve not in JUDGE_MODES:
            out.append("judge: chế độ phải là off | shadow | on")
        if (self.judge.verify != "off" or self.judge.approve != "off"):
            if ("typesafe", self.judge.model) not in enabled:
                out.append(f"judge: typesafe/{self.judge.model} chưa có trong danh mục hoặc đang tắt")
            elif not has_key("typesafe"):
                out.append("judge: TYPESAFE_API_KEY chưa có trong .env")
        if self.switches.rag not in RAG_CHOICES:
            out.append("rag: phải là sparse_colbert | none")
        return out
