""""Nima yangi": yangilanishdan keyingi birinchi ochilishda (CHANGELOG.md / CHANGELOG.ru.md dan)."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QHBoxLayout, QTextBrowser, QVBoxLayout

from app import changelog
from app.i18n import language, t
from app.paths import APP_VERSION

from .theme import C
from .scale import px
from .widgets import button, label


def entries_to_show(last_seen: str, current: str = APP_VERSION, lang: str | None = None) -> list[dict]:
    """Ko'rsatiladigan versiyalar: oxirgi ko'rilgandan keyingilari (bir necha versiya o'tkazilgan bo'lsa - hammasi).
    last_seen bo'sh (1.6.2 dan oldingi versiyadan yangilangan) - faqat joriy versiya."""
    entries = changelog.load(lang or language())
    if not last_seen:
        return [e for e in entries if e["version"] == current]
    return changelog.between(entries, last_seen, current)


class WhatsNewDialog(QDialog):
    def __init__(self, entries: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("news_title", v=APP_VERSION))
        self.setMinimumSize(px(560), px(460))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(px(24), px(20), px(24), px(18))
        lay.setSpacing(px(10))
        lay.addWidget(label(t("news_title", v=APP_VERSION), "H2"))
        lay.addWidget(label(t("news_hint"), "Muted", wrap=True))
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.document().setDefaultStyleSheet(
            f"h2 {{ font-size: {px(18)}px; margin: 10px 0 4px 0; }} h3 {{ color: {C['accent']}; font-size: {px(14)}px;"
            f" margin: 8px 0 2px 0; }} li {{ margin-bottom: 6px; }} code {{ background: {C['surface3']}; }}")
        self.view.setHtml(changelog.to_html(entries) or t("news_empty"))
        lay.addWidget(self.view, 1)
        ok = button(t("news_ok"), "Primary")
        ok.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(ok)
        lay.addLayout(row)
        ok.setFocus()
