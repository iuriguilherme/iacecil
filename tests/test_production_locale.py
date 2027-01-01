import logging

from iacecil.controllers._iacecil import production


def test_configure_locale_uses_preferred_when_available(monkeypatch):
    calls = []

    def fake_setlocale(category, loc):
        calls.append((category, loc))
        return loc

    monkeypatch.setattr(production.locale, "setlocale", fake_setlocale)

    result = production.configure_locale("pt_BR.UTF-8")

    assert result == "pt_BR.UTF-8"
    assert calls == [(production.locale.LC_ALL, "pt_BR.UTF-8")]


def test_configure_locale_falls_back_when_preferred_unavailable(monkeypatch, caplog):
    calls = []

    def fake_setlocale(category, loc):
        calls.append(loc)
        if loc == "pt_BR.UTF-8":
            raise production.locale.Error("unsupported locale setting")
        return loc

    monkeypatch.setattr(production.locale, "setlocale", fake_setlocale)
    logger = logging.getLogger("iacecil.test_locale")

    with caplog.at_level(logging.WARNING, logger=logger.name):
        result = production.configure_locale(
            "pt_BR.UTF-8",
            logger=logger,
            fallbacks=("en_GB.UTF-8", "C.UTF-8", "C"),
        )

    assert result == "en_GB.UTF-8"
    assert calls == ["pt_BR.UTF-8", "en_GB.UTF-8"]
    assert any("pt_BR.UTF-8" in rec.message for rec in caplog.records)
    assert all(rec.levelno < logging.ERROR for rec in caplog.records)


def test_configure_locale_skips_duplicates_and_empty(monkeypatch):
    calls = []

    def fake_setlocale(category, loc):
        calls.append(loc)
        if loc != "C":
            raise production.locale.Error("unsupported locale setting")
        return loc

    monkeypatch.setattr(production.locale, "setlocale", fake_setlocale)

    result = production.configure_locale(
        "",
        fallbacks=("", "pt_BR.UTF-8", "pt_BR.UTF-8", "C"),
    )

    assert result == "C"
    assert calls == ["pt_BR.UTF-8", "C"]


def test_configure_locale_returns_none_when_all_fail(monkeypatch, caplog):
    def fake_setlocale(category, loc):
        raise production.locale.Error("unsupported locale setting")

    monkeypatch.setattr(production.locale, "setlocale", fake_setlocale)
    logger = logging.getLogger("iacecil.test_locale_fail")

    with caplog.at_level(logging.ERROR, logger=logger.name):
        result = production.configure_locale(
            "pt_BR.UTF-8",
            logger=logger,
            fallbacks=("C",),
        )

    assert result is None
    assert any(rec.levelno == logging.ERROR for rec in caplog.records)


def test_configure_locale_reaches_posix_c_on_host():
    result = production.configure_locale("nonexistent_locale.UTF-8")
    assert result in production.DEFAULT_LOCALE_FALLBACKS
