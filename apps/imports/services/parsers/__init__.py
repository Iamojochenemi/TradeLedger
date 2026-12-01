from apps.imports.services.parsers.base import ParserRegistry


def register_parsers(registry: ParserRegistry) -> None:
    from apps.imports.services.parsers.mt5_deals import MT5DealsParser
    from apps.imports.services.parsers.mt5_orders import MT5OrdersParser

    # Order matters: a deals export also has an Order column, so the deals
    # parser must be tried before the orders parser.
    registry.register(MT5DealsParser)
    registry.register(MT5OrdersParser)


def get_registry() -> ParserRegistry:
    registry = ParserRegistry()
    register_parsers(registry)
    return registry
