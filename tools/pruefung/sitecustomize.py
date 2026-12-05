"""Simulierte Uhr: macht datetime.date.today() / datetime.datetime.now() zu einem festen Tag (nur in Scratch-Läufen)."""
import datetime as _dt
import os

_text = os.environ.get("SHS_FAKE_HEUTE")
if _text:
    _fest = _dt.datetime.fromisoformat(_text)
    _Date, _DateTime = _dt.date, _dt.datetime

    class _FakeDateTime(_DateTime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return cls.fromtimestamp(_fest.timestamp())
            return cls.fromtimestamp(_fest.timestamp(), tz)

        @classmethod
        def today(cls):
            return cls.fromtimestamp(_fest.timestamp())

        @classmethod
        def utcnow(cls):
            return cls.fromtimestamp(_fest.timestamp(), _dt.timezone.utc).replace(tzinfo=None)

    class _FakeDate(_Date):
        @classmethod
        def today(cls):
            return cls(_fest.year, _fest.month, _fest.day)

    _dt.datetime = _FakeDateTime
    _dt.date = _FakeDate
