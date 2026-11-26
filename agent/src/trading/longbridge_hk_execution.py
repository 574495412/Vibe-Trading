"""HK paper adapter using the installed SDK's HTTP quote transport.

Order journaling, cash buying power, ownership and server paper guard remain in
PaperExecution. No trade endpoint or account mode is switched by this adapter.
"""
from .longbridge_paper_execution import PaperExecution
from .longbridge_paper_runtime import private_values


class HKPaperExecution(PaperExecution):
    def __init__(self, credentials, root, *, hk_board_lots):
        super().__init__(credentials, root, hk_board_lots=hk_board_lots)
        values = private_values(credentials, ('LONGBRIDGE_APP_KEY', 'LONGBRIDGE_APP_SECRET', 'LONGBRIDGE_ACCESS_TOKEN'))
        cfg = self.api.Config.from_apikey(
            app_key=values['LONGBRIDGE_APP_KEY'], app_secret=values['LONGBRIDGE_APP_SECRET'],
            access_token=values['LONGBRIDGE_ACCESS_TOKEN'], enable_papertrading=True,
            enable_print_quote_packages=False, quote_transport=self.api.QuoteTransport.Http,
            http_url='https://openapi.longbridge.com',
            trade_ws_url='wss://openapi-trade.longbridge.com/v2',
            quote_ws_url='wss://openapi-quote.longbridge.com/v2')
        self.quote = self.api.QuoteContext(cfg)
