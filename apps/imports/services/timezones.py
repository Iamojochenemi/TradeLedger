"""Broker timezone resolution for import timestamps.

A fixed offset on the account overrides its IANA zone name, per the approved
schema. An unresolvable configuration is a file-level error: no row can be
placed in UTC without it.
"""

from datetime import timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class BrokerTimezoneError(Exception):
    """The account's broker timezone cannot be resolved."""


def resolve_broker_timezone(account) -> tzinfo:
    offset = account.broker_utc_offset_minutes
    if offset is not None:
        return timezone(timedelta(minutes=offset))

    name = (account.broker_timezone or "").strip()
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise BrokerTimezoneError(
            f"The account's broker timezone '{name}' could not be resolved."
        ) from exc
