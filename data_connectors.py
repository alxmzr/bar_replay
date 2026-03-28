"""
Data Connectors Module
Provides interfaces for different data sources: TVDatafeed, YFinance, MetaTrader5, Binance API
"""

import pandas as pd
import numpy as np
from typing import Optional, Dict, List, Tuple
from datetime import datetime, timedelta
import yfinance as yf
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DataConnector:
    """Base class for data connectors"""
    
    def __init__(self):
        pass
    
    def get_data(self, symbol: str, timeframe: str, start_date: datetime, 
                end_date: datetime) -> pd.DataFrame:
        """Get historical data for a symbol"""
        raise NotImplementedError
    
    def get_available_symbols(self) -> List[str]:
        """Get list of available symbols"""
        raise NotImplementedError


class YFinanceConnector(DataConnector):
    """Yahoo Finance data connector"""
    
    def __init__(self):
        super().__init__()
        logger.info("Initializing Yahoo Finance connector")
    
    def get_data(self, symbol: str, timeframe: str, start_date: datetime, 
                end_date: datetime) -> pd.DataFrame:
        """Get data from Yahoo Finance"""
        try:
            # Map timeframe to yfinance intervals
            timeframe_mapping = {
                '1m': '1m', '2m': '2m', '5m': '5m', '15m': '15m', 
                '30m': '30m', '60m': '60m', '1h': '60m',
                '1d': '1d', '5d': '5d', '1wk': '1wk', '1mo': '1mo'
            }
            
            interval = timeframe_mapping.get(timeframe, '1d')
            
            # Calculate period based on date range
            days_diff = (end_date - start_date).days
            if days_diff <= 7:
                period = '7d'
            elif days_diff <= 30:
                period = '1mo'
            elif days_diff <= 90:
                period = '3mo'
            elif days_diff <= 180:
                period = '6mo'
            elif days_diff <= 365:
                period = '1y'
            else:
                period = '2y'  # yfinance max for intraday is 60 days, but we'll handle this
            
            # For longer periods with intraday data, we need to fetch differently
            if interval in ['1m', '2m', '5m', '15m', '30m', '60m'] and days_diff > 60:
                logger.warning(f"Yahoo Finance limits intraday data to 60 days. Adjusting end date.")
                end_date = start_date + timedelta(days=60)
            
            ticker = yf.Ticker(symbol)
            data = ticker.history(
                period=period,
                interval=interval,
                start=start_date,
                end=end_date
            )
            
            if data.empty:
                logger.warning(f"No data found for {symbol}")
                return pd.DataFrame()
            
            # Reset index to make Date a column
            data.reset_index(inplace=True)
            
            # Ensure proper column names
            data.rename(columns={
                'Datetime': 'Date' if interval in ['1m', '2m', '5m', '15m', '30m', '60m'] else 'Date',
                'Date': 'Date'
            }, inplace=True)
            
            # Convert to proper datetime
            data['Date'] = pd.to_datetime(data['Date'])
            
            # Ensure we have all required columns
            required_columns = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume']
            for col in required_columns:
                if col not in data.columns:
                    if col == 'Date':
                        data['Date'] = pd.to_datetime(data.index)
                    else:
                        data[col] = np.nan
            
            # Sort by date
            data = data.sort_values('Date').reset_index(drop=True)
            
            logger.info(f"Successfully fetched {len(data)} bars for {symbol}")
            return data
            
        except Exception as e:
            logger.error(f"Error fetching data from Yahoo Finance: {e}")
            return pd.DataFrame()
    
    def get_available_symbols(self) -> List[str]:
        """Get list of popular symbols (limited for Yahoo Finance)"""
        return [
            'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA', 'META', 'NVDA', 'AMD',
            'NFLX', 'DIS', 'PYPL', 'ADBE', 'INTC', 'CRM', 'IBM', 'ORCL',
            'CSCO', 'QCOM', 'AMGN', 'GILD', 'VRTX', 'REGN', 'ILMN', 'BIIB',
            'VRTX', 'MRNA', 'BNTX', 'PFE', 'MRK', 'JNJ', 'ABBV', 'LLY',
            'NKE', 'SBUX', 'MCD', 'KO', 'PEP', 'WMT', 'TGT', 'COST', 'HD',
            'LOW', 'HOME', 'BBY', 'F', 'GM', 'T', 'VZ', 'TMUS', 'CMCSA'
        ]


class MetaTrader5Connector(DataConnector):
    """MetaTrader 5 data connector"""
    
    def __init__(self):
        super().__init__()
        try:
            import MetaTrader5 as mt5
            self.mt5 = mt5
            logger.info("Initializing MetaTrader 5 connector")
        except ImportError:
            logger.error("MetaTrader5 library not found. Please install with: pip install MetaTrader5")
            self.mt5 = None
    
    def get_data(self, symbol: str, timeframe: str, start_date: datetime, 
                end_date: datetime) -> pd.DataFrame:
        """Get data from MetaTrader 5"""
        if not self.mt5:
            logger.error("MetaTrader5 not available")
            return pd.DataFrame()
        
        try:
            # Initialize MT5 connection
            if not self.mt5.initialize():
                logger.error(f"Failed to initialize MT5: {self.mt5.last_error()}")
                return pd.DataFrame()
            
            # Map timeframe to MT5 constants
            timeframe_mapping = {
                '1m': self.mt5.TIMEFRAME_M1,
                '2m': self.mt5.TIMEFRAME_M2,
                '5m': self.mt5.TIMEFRAME_M5,
                '15m': self.mt5.TIMEFRAME_M15,
                '30m': self.mt5.TIMEFRAME_M30,
                '60m': self.mt5.TIMEFRAME_H1,
                '1h': self.mt5.TIMEFRAME_H1,
                '2h': self.mt5.TIMEFRAME_H2,
                '4h': self.mt5.TIMEFRAME_H4,
                '1d': self.mt5.TIMEFRAME_D1,
                '1w': self.mt5.TIMEFRAME_W1,
                '1mn': self.mt5.TIMEFRAME_MN1
            }
            
            mt5_timeframe = timeframe_mapping.get(timeframe, self.mt5.TIMEFRAME_D1)
            
            # Get rates
            rates = self.mt5.copy_rates_range(
                symbol,
                mt5_timeframe,
                start_date,
                end_date
            )
            
            if rates is None or len(rates) == 0:
                logger.warning(f"No data found for {symbol}")
                return pd.DataFrame()
            
            # Convert to DataFrame
            data = pd.DataFrame(rates)
            data['Date'] = pd.to_datetime(data['time'], unit='s')
            data = data.drop('time', axis=1)
            
            # Rename columns to match expected format
            data.rename(columns={
                'open': 'Open',
                'high': 'High', 
                'low': 'Low',
                'close': 'Close',
                'tick_volume': 'Volume',
                'real_volume': 'RealVolume'
            }, inplace=True)
            
            # Sort by date
            data = data.sort_values('Date').reset_index(drop=True)
            
            logger.info(f"Successfully fetched {len(data)} bars for {symbol}")
            return data
            
        except Exception as e:
            logger.error(f"Error fetching data from MetaTrader 5: {e}")
            return pd.DataFrame()
        finally:
            # Shutdown MT5 connection
            self.mt5.shutdown()
    
    def get_available_symbols(self) -> List[str]:
        """Get list of available symbols from MT5"""
        if not self.mt5:
            return []
        
        try:
            if not self.mt5.initialize():
                return []
            
            symbols = self.mt5.symbols_get()
            symbol_list = [symbol.name for symbol in symbols if symbol.select]
            
            # Shutdown connection
            self.mt5.shutdown()
            
            return symbol_list[:100]  # Return first 100 symbols
            
        except Exception as e:
            logger.error(f"Error getting symbols from MT5: {e}")
            return []


class BinanceConnector(DataConnector):
    """Binance API data connector"""
    
    def __init__(self, api_key: str = "", api_secret: str = ""):
        super().__init__()
        self.api_key = api_key
        self.api_secret = api_secret
        
        try:
            from binance.client import Client
            self.client = Client(api_key, api_secret)
            logger.info("Initializing Binance connector")
        except ImportError:
            logger.error("python-binance library not found. Please install with: pip install python-binance")
            self.client = None
    
    def get_data(self, symbol: str, timeframe: str, start_date: datetime, 
                end_date: datetime) -> pd.DataFrame:
        """Get data from Binance API"""
        if not self.client:
            logger.error("Binance client not available")
            return pd.DataFrame()
        
        try:
            # Map timeframe to Binance intervals
            timeframe_mapping = {
                '1m': '1m', '2m': '2m', '3m': '3m', '5m': '5m', '15m': '15m',
                '30m': '30m', '1h': '1h', '2h': '2h', '4h': '4h', '6h': '6h',
                '8h': '8h', '12h': '12h', '1d': '1d', '3d': '3d', '1w': '1w', '1mn': '1M'
            }
            
            interval = timeframe_mapping.get(timeframe, '1d')
            
            # Get klines (candlestick data)
            klines = self.client.get_historical_klines(
                symbol,
                interval,
                start_date.strftime('%d %b, %Y'),
                end_date.strftime('%d %b, %Y')
            )
            
            if not klines:
                logger.warning(f"No data found for {symbol}")
                return pd.DataFrame()
            
            # Convert to DataFrame
            data = pd.DataFrame(klines, columns=[
                'OpenTime', 'Open', 'High', 'Low', 'Close', 'Volume',
                'CloseTime', 'QuoteAssetVolume', 'NumberOfTrades',
                'TakerBuyBaseAssetVolume', 'TakerBuyQuoteAssetVolume', 'Ignore'
            ])
            
            # Convert data types
            data['Open'] = data['Open'].astype(float)
            data['High'] = data['High'].astype(float)
            data['Low'] = data['Low'].astype(float)
            data['Close'] = data['Close'].astype(float)
            data['Volume'] = data['Volume'].astype(float)
            
            # Convert timestamps to datetime
            data['Date'] = pd.to_datetime(data['OpenTime'], unit='ms')
            data['CloseTime'] = pd.to_datetime(data['CloseTime'], unit='ms')
            
            # Select and reorder columns
            data = data[['Date', 'Open', 'High', 'Low', 'Close', 'Volume']]
            
            # Sort by date
            data = data.sort_values('Date').reset_index(drop=True)
            
            logger.info(f"Successfully fetched {len(data)} bars for {symbol}")
            return data
            
        except Exception as e:
            logger.error(f"Error fetching data from Binance: {e}")
            return pd.DataFrame()
    
    def get_available_symbols(self) -> List[str]:
        """Get list of available trading pairs from Binance"""
        if not self.client:
            return []
        
        try:
            exchange_info = self.client.get_exchange_info()
            symbols = [symbol['symbol'] for symbol in exchange_info['symbols'] 
                      if symbol['status'] == 'TRADING']
            
            # Filter for common quote assets and return first 100
            common_pairs = [s for s in symbols if s.endswith(('USDT', 'BTC', 'ETH', 'BNB'))]
            return common_pairs[:100]
            
        except Exception as e:
            logger.error(f"Error getting symbols from Binance: {e}")
            return []


class TVDatafeedConnector(DataConnector):
    """TradingView data connector using tvdatafeed library"""
    
    def __init__(self):
        super().__init__()
        try:
            from tvDatafeed import TvDatafeed
            self.tv = TvDatafeed()
            logger.info("Initializing TradingView data connector")
        except ImportError:
            logger.error("tvDatafeed library not found. Please install with: pip install tvDatafeed")
            self.tv = None
    
    def get_data(self, symbol: str, timeframe: str, start_date: datetime, 
                end_date: datetime) -> pd.DataFrame:
        """Get data from TradingView"""
        if not self.tv:
            logger.error("TradingView connector not available")
            return pd.DataFrame()
        
        try:
            # Map timeframe to TradingView intervals
            timeframe_mapping = {
                '1m': '1 minute', '2m': '2 minute', '3m': '3 minute', '5m': '5 minute',
                '15m': '15 minute', '30m': '30 minute', '1h': '1 hour', '2h': '2 hour',
                '4h': '4 hour', '1d': '1 day', '1w': '1 week', '1mn': '1 month'
            }
            
            interval = timeframe_mapping.get(timeframe, '1 day')
            
            # Get data
            data = self.tv.get_hist(
                symbol=symbol,
                exchange='NSE',  # Default exchange, can be made configurable
                interval=interval,
                n_bars=1000  # Get last 1000 bars
            )
            
            if data is None or data.empty:
                logger.warning(f"No data found for {symbol}")
                return pd.DataFrame()
            
            # Reset index to make Date a column
            data.reset_index(inplace=True)
            
            # Rename columns to match expected format
            data.rename(columns={
                'datetime': 'Date',
                'open': 'Open',
                'high': 'High',
                'low': 'Low', 
                'close': 'Close',
                'volume': 'Volume'
            }, inplace=True)
            
            # Filter by date range
            data = data[(data['Date'] >= start_date) & (data['Date'] <= end_date)]
            
            # Sort by date
            data = data.sort_values('Date').reset_index(drop=True)
            
            logger.info(f"Successfully fetched {len(data)} bars for {symbol}")
            return data
            
        except Exception as e:
            logger.error(f"Error fetching data from TradingView: {e}")
            return pd.DataFrame()
    
    def get_available_symbols(self) -> List[str]:
        """Get list of available symbols (limited for demo)"""
        return [
            'RELIANCE', 'TCS', 'HDFCBANK', 'INFY', 'HINDUNILVR', 'ICICIBANK',
            'SBIN', 'AXISBANK', 'KOTAKBANK', 'BAJFINANCE', 'MARUTI', 'HCLTECH',
            'WIPRO', 'NESTLEIND', 'TECHM', 'ADANIPORTS', 'ASIANPAINT', 'BAJAJFINSV',
            'BPCL', 'BRITANNIA', 'CIPLA', 'COALINDIA', 'DIVISLAB', 'DRREDDY',
            'EICHERMOT', 'GRASIM', 'HDFC', 'HDFCLIFE', 'HEROMOTOCO', 'HINDALCO',
            'HINDZINC', 'ITC', 'JSWSTEEL', 'LT', 'M&M', 'NTPC', 'ONGC', 'POWERGRID',
            'RECLTD', 'SHREECEM', 'SUNPHARMA', 'TATACONSUM', 'TATAMOTORS', 'TATASTEEL',
            'TITAN', 'ULTRACEMCO', 'UPL', 'VEDL', 'WIPRO', 'YESBANK'
        ]


class DataManager:
    """Manager class to handle multiple data connectors"""
    
    def __init__(self):
        self.connectors = {
            'yfinance': YFinanceConnector(),
            'metatrader5': MetaTrader5Connector(),
            'binance': BinanceConnector(),
            'tvdatafeed': TVDatafeedConnector()
        }
    
    def get_data(self, symbol: str, timeframe: str, start_date: datetime, 
                end_date: datetime, preferred_source: str = 'yfinance') -> pd.DataFrame:
        """Get data using preferred source, fallback to others if needed"""
        
        # Try preferred source first
        if preferred_source in self.connectors:
            data = self.connectors[preferred_source].get_data(symbol, timeframe, start_date, end_date)
            if not data.empty:
                return data
        
        # Try other sources as fallback
        for source_name, connector in self.connectors.items():
            if source_name != preferred_source:
                data = connector.get_data(symbol, timeframe, start_date, end_date)
                if not data.empty:
                    logger.info(f"Using fallback source: {source_name}")
                    return data
        
        logger.error(f"No data available for {symbol} from any source")
        return pd.DataFrame()
    
    def get_available_symbols(self, source: str = 'yfinance') -> List[str]:
        """Get available symbols from specified source"""
        if source in self.connectors:
            return self.connectors[source].get_available_symbols()
        return []
    
    def get_all_symbols(self) -> Dict[str, List[str]]:
        """Get available symbols from all sources"""
        all_symbols = {}
        for source_name, connector in self.connectors.items():
            try:
                symbols = connector.get_available_symbols()
                all_symbols[source_name] = symbols
            except Exception as e:
                logger.error(f"Error getting symbols from {source_name}: {e}")
                all_symbols[source_name] = []
        
        return all_symbols


# Example usage
if __name__ == "__main__":
    # Initialize data manager
    data_manager = DataManager()
    
    # Get sample data
    end_date = datetime.now()
    start_date = end_date - timedelta(days=30)
    
    # Try to get Apple stock data
    data = data_manager.get_data('AAPL', '1d', start_date, end_date, 'yfinance')
    
    if not data.empty:
        print(f"Successfully loaded {len(data)} bars")
        print(data.head())
    else:
        print("Failed to load data")
    
    # Get available symbols
    symbols = data_manager.get_available_symbols('yfinance')
    print(f"Available symbols: {symbols[:10]}...")