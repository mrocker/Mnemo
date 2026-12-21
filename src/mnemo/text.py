"""Text that agents read, in the user's language (design §4.5, D9)."""

import os

from .config import Config

STRINGS = {
    "en": {
        "doing": "Doing",
        "stopped_at": "Stopped at",
        "next": "Next",
        "open_questions": "Open questions",
        "no_state": "No handoff yet.",
    },
    "zh": {
        "doing": "在做",
        "stopped_at": "停在哪",
        "next": "下一步",
        "open_questions": "未决问题",
        "no_state": "还没有交接记录。",
    },
}


def language(cfg: Config) -> str:
    """`language` from config.toml, else the first set of LC_ALL, LC_MESSAGES, LANG; English by default."""
    if cfg.language in STRINGS:
        return cfg.language
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(var):
            return "zh" if value.lower().startswith("zh") else "en"
    return "en"


def t(key: str, lang: str) -> str:
    return STRINGS[lang][key]
