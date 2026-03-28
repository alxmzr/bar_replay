"""
Shadow Algo Strategy System
Implements the three main modules: Shadow Detector, Execution Simulator, and Interface
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class PositionType(Enum):
    LONG = "LONG"
    SHORT = "SHORT"
    NONE = "NONE"


@dataclass
class ShadowLevel:
    """Represents a shadow level with its properties"""
    price: float
    level_type: str  # 'upper', 'lower', 'range'
    strength: float  # 0.0 to 1.0
    timeframe: str   # 'D1', 'W1'
    confluence: bool = False


@dataclass
class TradeSetup:
    """Represents a potential trade setup"""
    entry_price: float
    stop_loss: float
    take_profit: float
    position_type: PositionType
    risk_reward: float
    confidence: float
    timestamp: pd.Timestamp


@dataclass
class AccountState:
    """Represents account state for risk management"""
    equity: float
    risk_per_trade: float  # as decimal, e.g., 0.01 for 1%
    current_position: PositionType = PositionType.NONE
    position_size: float = 0.0
    stop_loss: float = 0.0
    take_profit: float = 0.0


class ShadowDetector:
    """Module for detecting shadows and ranges in price action"""
    
    def __init__(self, upper_shadow_threshold: float = 0.7, 
                 lower_shadow_threshold: float = 0.7,
                 atr_period: int = 14, range_threshold: float = 0.3):
        """
        Initialize Shadow Detector
        
        Args:
            upper_shadow_threshold: Minimum ratio of upper shadow to total range
            lower_shadow_threshold: Minimum ratio of lower shadow to total range  
            atr_period: Period for ATR calculation
            range_threshold: Maximum ATR ratio to consider as range
        """
        self.upper_shadow_threshold = upper_shadow_threshold
        self.lower_shadow_threshold = lower_shadow_threshold
        self.atr_period = atr_period
        self.range_threshold = range_threshold
    
    def calculate_atr(self, data: pd.DataFrame, period: int = 14) -> pd.Series:
        """Calculate Average True Range"""
        high_low = data['High'] - data['Low']
        high_close = abs(data['High'] - data['Close'].shift())
        low_close = abs(data['Low'] - data['Close'].shift())
        
        true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = true_range.rolling(window=period).mean()
        return atr
    
    def detect_shadows(self, data: pd.DataFrame) -> List[ShadowLevel]:
        """Detect upper and lower shadows in the data"""
        shadows = []
        
        for i, row in data.iterrows():
            open_price = row['Open']
            close_price = row['Close']
            high_price = row['High']
            low_price = row['Low']
            
            body_high = max(open_price, close_price)
            body_low = min(open_price, close_price)
            total_range = high_price - low_price
            
            if total_range == 0:
                continue
            
            # Calculate shadow ratios
            upper_shadow = high_price - body_high
            lower_shadow = body_low - low_price
            
            upper_ratio = upper_shadow / total_range
            lower_ratio = lower_shadow / total_range
            
            # Detect upper shadow
            if upper_ratio >= self.upper_shadow_threshold:
                shadow = ShadowLevel(
                    price=high_price,
                    level_type='upper',
                    strength=upper_ratio,
                    timeframe='D1'  # Default, will be updated by confluence detection
                )
                shadows.append(shadow)
            
            # Detect lower shadow
            if lower_ratio >= self.lower_shadow_threshold:
                shadow = ShadowLevel(
                    price=low_price,
                    level_type='lower',
                    strength=lower_ratio,
                    timeframe='D1'
                )
                shadows.append(shadow)
        
        return shadows
    
    def detect_ranges(self, data: pd.DataFrame) -> List[ShadowLevel]:
        """Detect narrow range zones (flat zones)"""
        ranges = []
        atr = self.calculate_atr(data, self.atr_period)
        
        for i, row in data.iterrows():
            total_range = row['High'] - row['Low']
            current_atr = atr.iloc[i] if pd.notna(atr.iloc[i]) else 0
            
            if current_atr > 0:
                range_ratio = total_range / current_atr
                
                # If range is significantly smaller than ATR, it's a flat zone
                if range_ratio <= self.range_threshold:
                    range_level = ShadowLevel(
                        price=(row['High'] + row['Low']) / 2,
                        level_type='range',
                        strength=1.0 - range_ratio,  # Higher strength for tighter ranges
                        timeframe='D1'
                    )
                    ranges.append(range_level)
        
        return ranges
    
    def detect_confluence(self, d1_data: pd.DataFrame, w1_data: pd.DataFrame) -> Dict[str, List[ShadowLevel]]:
        """Detect confluence between D1 and W1 timeframes"""
        d1_shadows = self.detect_shadows(d1_data)
        w1_shadows = self.detect_shadows(w1_data)
        
        confluence_levels = {
            'upper': [],
            'lower': [],
            'range': []
        }
        
        # Check for confluence between D1 and W1 shadows
        for d1_shadow in d1_shadows:
            for w1_shadow in w1_shadows:
                # Check if prices are within 0.5% of each other
                price_diff = abs(d1_shadow.price - w1_shadow.price) / d1_shadow.price
                
                if price_diff <= 0.005:  # 0.5% tolerance
                    # Create confluence level with combined strength
                    combined_strength = (d1_shadow.strength + w1_shadow.strength) / 2
                    
                    confluent_shadow = ShadowLevel(
                        price=d1_shadow.price,
                        level_type=d1_shadow.level_type,
                        strength=combined_strength,
                        timeframe='D1+W1',
                        confluence=True
                    )
                    
                    confluence_levels[d1_shadow.level_type].append(confluent_shadow)
        
        return confluence_levels


class ExecutionSimulator:
    """Module for simulating trade execution and risk management"""
    
    def __init__(self, initial_equity: float = 10000.0, risk_per_trade: float = 0.01):
        """
        Initialize Execution Simulator
        
        Args:
            initial_equity: Starting account balance
            risk_per_trade: Risk per trade as decimal (e.g., 0.01 for 1%)
        """
        self.account = AccountState(
            equity=initial_equity,
            risk_per_trade=risk_per_trade
        )
        self.trade_history = []
        self.equity_curve = [initial_equity]
    
    def calculate_position_size(self, entry_price: float, stop_loss: float) -> float:
        """Calculate position size based on risk management"""
        if stop_loss == 0 or entry_price == stop_loss:
            return 0.0
        
        risk_per_trade_amount = self.account.equity * self.account.risk_per_trade
        risk_per_unit = abs(entry_price - stop_loss)
        
        if risk_per_unit == 0:
            return 0.0
        
        position_size = risk_per_trade_amount / risk_per_unit
        return position_size
    
    def place_trade(self, setup: TradeSetup) -> bool:
        """Place a trade based on the setup"""
        if self.account.current_position != PositionType.NONE:
            logger.warning("Cannot place new trade: position already open")
            return False
        
        # Calculate position size
        position_size = self.calculate_position_size(setup.entry_price, setup.stop_loss)
        
        if position_size <= 0:
            logger.warning("Invalid position size calculated")
            return False
        
        # Update account state
        self.account.current_position = setup.position_type
        self.account.position_size = position_size
        self.account.stop_loss = setup.stop_loss
        self.account.take_profit = setup.take_profit
        
        # Log trade entry
        trade_entry = {
            'timestamp': setup.timestamp,
            'type': setup.position_type.value,
            'entry_price': setup.entry_price,
            'stop_loss': setup.stop_loss,
            'take_profit': setup.take_profit,
            'position_size': position_size,
            'equity': self.account.equity,
            'risk_reward': setup.risk_reward
        }
        
        self.trade_history.append(trade_entry)
        logger.info(f"Trade placed: {setup.position_type.value} at {setup.entry_price}")
        
        return True
    
    def check_exit_conditions(self, current_price: float, timestamp: pd.Timestamp) -> Optional[Dict]:
        """Check if trade should be exited and return result"""
        if self.account.current_position == PositionType.NONE:
            return None
        
        exit_type = None
        exit_price = current_price
        pnl = 0.0
        
        # Check stop loss
        if (self.account.current_position == PositionType.LONG and 
            current_price <= self.account.stop_loss):
            exit_type = 'STOP_LOSS'
            exit_price = self.account.stop_loss
        elif (self.account.current_position == PositionType.SHORT and 
              current_price >= self.account.stop_loss):
            exit_type = 'STOP_LOSS'
            exit_price = self.account.stop_loss
        
        # Check take profit
        elif (self.account.current_position == PositionType.LONG and 
              current_price >= self.account.take_profit):
            exit_type = 'TAKE_PROFIT'
            exit_price = self.account.take_profit
        elif (self.account.current_position == PositionType.SHORT and 
              current_price <= self.account.take_profit):
            exit_type = 'TAKE_PROFIT'
            exit_price = self.account.take_profit
        
        if exit_type:
            # Calculate P&L
            if self.account.current_position == PositionType.LONG:
                pnl = (exit_price - self.account.equity) * self.account.position_size
            else:
                pnl = (self.account.equity - exit_price) * self.account.position_size
            
            # Update equity
            self.account.equity += pnl
            
            # Update equity curve
            self.equity_curve.append(self.account.equity)
            
            # Log trade exit
            trade_exit = {
                'timestamp': timestamp,
                'exit_type': exit_type,
                'exit_price': exit_price,
                'pnl': pnl,
                'equity': self.account.equity
            }
            
            # Update last trade entry with exit info
            if self.trade_history:
                self.trade_history[-1].update(trade_exit)
            
            # Reset account state
            self.account.current_position = PositionType.NONE
            self.account.position_size = 0.0
            self.account.stop_loss = 0.0
            self.account.take_profit = 0.0
            
            logger.info(f"Trade exited: {exit_type} at {exit_price}, P&L: {pnl}")
            
            return trade_exit
        
        return None
    
    def get_performance_metrics(self) -> Dict:
        """Calculate performance metrics"""
        if not self.trade_history:
            return {}
        
        profits = [trade.get('pnl', 0) for trade in self.trade_history if 'pnl' in trade]
        
        if not profits:
            return {}
        
        winning_trades = [p for p in profits if p > 0]
        losing_trades = [p for p in profits if p < 0]
        
        win_rate = len(winning_trades) / len(profits) if profits else 0
        profit_factor = sum(winning_trades) / abs(sum(losing_trades)) if losing_trades else float('inf')
        
        # Calculate max drawdown
        peak = self.equity_curve[0]
        max_drawdown = 0
        for equity in self.equity_curve:
            if equity > peak:
                peak = equity
            drawdown = (peak - equity) / peak
            max_drawdown = max(max_drawdown, drawdown)
        
        return {
            'total_trades': len(self.trade_history),
            'win_rate': win_rate,
            'profit_factor': profit_factor,
            'max_drawdown': max_drawdown,
            'total_pnl': sum(profits),
            'average_win': np.mean(winning_trades) if winning_trades else 0,
            'average_loss': np.mean(losing_trades) if losing_trades else 0,
            'equity_curve': self.equity_curve
        }


class ShadowAlgoStrategy:
    """Main Shadow Algo Strategy orchestrating all modules"""
    
    def __init__(self, initial_equity: float = 10000.0, risk_per_trade: float = 0.01):
        self.shadow_detector = ShadowDetector()
        self.execution_simulator = ExecutionSimulator(initial_equity, risk_per_trade)
        
        # Strategy parameters
        self.rr_ratio = 2.0  # Risk-Reward ratio
        self.min_confidence = 0.7  # Minimum confidence for trade setup
    
    def analyze_bar(self, current_bar: pd.Series, d1_data: pd.DataFrame, 
                   w1_data: pd.DataFrame, timestamp: pd.Timestamp) -> Optional[TradeSetup]:
        """Analyze current bar and generate trade setup if conditions are met"""
        
        # Detect shadows and ranges
        confluence_levels = self.shadow_detector.detect_confluence(d1_data, w1_data)
        
        # Look for trade opportunities
        setup = self._generate_trade_setup(current_bar, confluence_levels, timestamp)
        
        if setup and setup.confidence >= self.min_confidence:
            return setup
        
        return None
    
    def _generate_trade_setup(self, current_bar: pd.Series, 
                             confluence_levels: Dict[str, List[ShadowLevel]], 
                             timestamp: pd.Timestamp) -> Optional[TradeSetup]:
        """Generate trade setup based on shadow analysis"""
        
        open_price = current_bar['Open']
        close_price = current_bar['Close']
        high_price = current_bar['High']
        low_price = current_bar['Low']
        
        # Look for bullish setup (long position)
        if close_price > open_price:  # Bullish candle
            # Check for lower shadow confluence (support)
            lower_shadows = confluence_levels.get('lower', [])
            
            for shadow in lower_shadows:
                # Check if price is near the shadow level
                if low_price <= shadow.price * 1.005:  # Within 0.5%
                    entry_price = shadow.price
                    stop_loss = shadow.price * 0.995  # 0.5% below
                    take_profit = entry_price + (entry_price - stop_loss) * self.rr_ratio
                    
                    confidence = shadow.strength
                    
                    return TradeSetup(
                        entry_price=entry_price,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                        position_type=PositionType.LONG,
                        risk_reward=self.rr_ratio,
                        confidence=confidence,
                        timestamp=timestamp
                    )
        
        # Look for bearish setup (short position)
        elif close_price < open_price:  # Bearish candle
            # Check for upper shadow confluence (resistance)
            upper_shadows = confluence_levels.get('upper', [])
            
            for shadow in upper_shadows:
                # Check if price is near the shadow level
                if high_price >= shadow.price * 0.995:  # Within 0.5%
                    entry_price = shadow.price
                    stop_loss = shadow.price * 1.005  # 0.5% above
                    take_profit = entry_price - (stop_loss - entry_price) * self.rr_ratio
                    
                    confidence = shadow.strength
                    
                    return TradeSetup(
                        entry_price=entry_price,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                        position_type=PositionType.SHORT,
                        risk_reward=self.rr_ratio,
                        confidence=confidence,
                        timestamp=timestamp
                    )
        
        return None
    
    def process_bar(self, current_bar: pd.Series, d1_data: pd.DataFrame, 
                   w1_data: pd.DataFrame, timestamp: pd.Timestamp) -> Dict:
        """Process a single bar and return results"""
        
        # Check for existing trade exit
        exit_result = self.execution_simulator.check_exit_conditions(
            current_bar['Close'], timestamp
        )
        
        # Generate new trade setup if no position
        if (self.execution_simulator.account.current_position == PositionType.NONE and 
            not exit_result):  # Only generate setup if not exiting
            
            setup = self.analyze_bar(current_bar, d1_data, w1_data, timestamp)
            
            if setup:
                success = self.execution_simulator.place_trade(setup)
                if success:
                    return {
                        'action': 'TRADE_PLACED',
                        'setup': setup,
                        'account_state': self.execution_simulator.account
                    }
        
        return {
            'action': 'NO_ACTION' if not exit_result else 'TRADE_EXITED',
            'exit_result': exit_result,
            'account_state': self.execution_simulator.account
        }
    
    def get_performance_report(self) -> Dict:
        """Get complete performance report"""
        metrics = self.execution_simulator.get_performance_metrics()
        trade_history = self.execution_simulator.trade_history
        
        return {
            'metrics': metrics,
            'trade_history': trade_history,
            'current_account': self.execution_simulator.account
        }


# Example usage and testing
if __name__ == "__main__":
    # Create sample data for testing
    dates = pd.date_range('2023-01-01', periods=100, freq='D')
    np.random.seed(42)
    
    # Generate sample price data
    prices = 100 + np.cumsum(np.random.randn(100) * 0.5)
    
    sample_data = pd.DataFrame({
        'Date': dates,
        'Open': prices * (1 + np.random.randn(100) * 0.001),
        'High': prices * (1 + abs(np.random.randn(100)) * 0.01),
        'Low': prices * (1 - abs(np.random.randn(100)) * 0.01),
        'Close': prices,
        'Volume': np.random.randint(1000, 10000, 100)
    })
    
    # Initialize strategy
    strategy = ShadowAlgoStrategy(initial_equity=10000, risk_per_trade=0.01)
    
    # Process each bar
    for i, row in sample_data.iterrows():
        if i < 14:  # Skip first few bars for ATR calculation
            continue
            
        # Create D1 and W1 data slices
        d1_slice = sample_data.iloc[max(0, i-30):i+1].copy()
        w1_slice = sample_data.iloc[max(0, i-100):i+1:7].copy()  # Weekly data
        
        result = strategy.process_bar(row, d1_slice, w1_slice, row['Date'])
        
        if result['action'] != 'NO_ACTION':
            print(f"Bar {i}: {result['action']}")
    
    # Get performance report
    report = strategy.get_performance_report()
    print("\nPerformance Report:")
    print(f"Total Trades: {report['metrics'].get('total_trades', 0)}")
    print(f"Win Rate: {report['metrics'].get('win_rate', 0):.2%}")
    print(f"Profit Factor: {report['metrics'].get('profit_factor', 0):.2f}")
    print(f"Max Drawdown: {report['metrics'].get('max_drawdown', 0):.2%}")
    print(f"Total P&L: ${report['metrics'].get('total_pnl', 0):.2f}")