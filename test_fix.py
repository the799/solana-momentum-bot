from config.settings import Settings
from data.market_scanner import MarketScanner

# Test with USE_REAL_MARKET_DATA=True
config = Settings()
config.USE_REAL_MARKET_DATA = True
scanner = MarketScanner(config)
print('With USE_REAL_MARKET_DATA=True:')
print('  data_client.use_mock:', scanner.data_client.use_mock)
print('  data_client.config is not None:', scanner.data_client.config is not None)

# Test with default (USE_REAL_MARKET_DATA=False)
config2 = Settings()
scanner2 = MarketScanner(config2)
print('With USE_REAL_MARKET_DATA=False (default):')
print('  data_client.use_mock:', scanner2.data_client.use_mock)