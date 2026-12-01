"""Write services for trade executions.

An execution always belongs to the account of its trade. That rule is enforced
by the model, and this service refuses a mismatch before anything is written so
the caller gets a clear error instead of silently repaired data.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.journal.models import Trade, TradeExecution

ZERO = Decimal("0")


class DuplicateDealTicket(ValidationError):
    """Raised when a deal ticket already exists in the same account."""

    def __init__(self, account=None, ticket=""):
        self.ticket = ticket
        super().__init__(
            {
                "external_deal_ticket": (
                    f"Deal ticket {ticket} already exists in this trading account."
                )
            }
        )


def _ticket_exists(account_id, ticket):
    """Whether the account already holds a deal ticket."""
    if not ticket:
        return False
    return TradeExecution.objects.filter(
        account_id=account_id,
        external_deal_ticket=ticket,
    ).exists()


def validate_execution_account(trade, account):
    """Return the trade's account, rejecting a mismatched supplied account."""
    if account is not None and account.pk != trade.account_id:
        raise ValidationError(
            {"account": "The execution account must match the account of its trade."}
        )
    return trade.account


def create_execution(
    *,
    trade,
    deal_direction,
    entry_classification,
    price,
    volume,
    executed_at,
    account=None,
    commission=ZERO,
    swap=ZERO,
    fee=ZERO,
    profit=ZERO,
    external_deal_ticket="",
    external_order_ticket="",
    external_position_id="",
    source=None,
    import_batch=None,
    raw_source_data=None,
):
    """Create one execution row for a trade.

    ``source`` is derived from ``import_batch``: imported executions must
    reference a batch, manual executions must not. Supplying a contradictory
    ``source`` is rejected rather than overridden.
    """
    validate_execution_account(trade, account)

    derived_source = (
        TradeExecution.Source.IMPORTED
        if import_batch is not None
        else TradeExecution.Source.MANUAL
    )
    if source is not None and source != derived_source:
        raise ValidationError(
            {
                "source": (
                    "An execution with an import batch is imported, and an "
                    "execution without one is manual."
                )
            }
        )
    if derived_source == TradeExecution.Source.IMPORTED and trade.source != Trade.Source.IMPORTED:
        raise ValidationError(
            {"source": "An imported execution requires the trade to be imported."}
        )

    ticket = (external_deal_ticket or "").strip()

    if _ticket_exists(trade.account_id, ticket):
        raise DuplicateDealTicket(trade.account, ticket)

    execution = TradeExecution(
        trade=trade,
        account=trade.account,
        external_deal_ticket=ticket,
        external_order_ticket=(external_order_ticket or "").strip(),
        external_position_id=(external_position_id or "").strip(),
        deal_direction=deal_direction,
        entry_classification=entry_classification,
        price=price,
        volume=volume,
        commission=commission,
        swap=swap,
        fee=fee,
        profit=profit,
        executed_at=executed_at,
        source=derived_source,
        import_batch=import_batch,
        raw_source_data=raw_source_data,
    )

    # The unique index is the last line of defence (another writer may commit
    # between the pre-check and the insert). The handler must sit outside the
    # atomic block: after an IntegrityError the surrounding transaction is
    # unusable until its savepoint has been rolled back, so querying inside
    # would raise TransactionManagementError instead of DuplicateDealTicket.
    try:
        with transaction.atomic():
            execution.full_clean()
            execution.save()
    except IntegrityError as exc:
        if _ticket_exists(trade.account_id, ticket):
            raise DuplicateDealTicket(trade.account, ticket) from exc
        raise
    return execution
