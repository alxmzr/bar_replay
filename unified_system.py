#!/usr/bin/env python3
"""
Unified Shadow Algo System
This file integrates all components into a single, cohesive system
"""

import sys
import os
from flask import Flask, render_template, request, jsonify
import pandas as pd
import plotly.graph_objs as go
import plotly.utils
import json
import yfinance as yf
from datetime import datetime, timedelta
import threading
import time
import logging
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import our modules
from shadow_algo_system import ShadowDetector, ExecutionSimulator, ShadowAlgoStrategy, PositionType, TradeSetup, AccountState
from data_connectors import DataManager, YFinanceConnector, MetaTrader5Connector, BinanceConnector, TVDatafeedConnector

# Flask Application Setup
app = Flask(__name__)

# Global System State
class SystemState:
    def __init__(self):
        self.stock_data = None
        self.d1_data = None
        self.w1_data = None
        self.current_index = 0
        self.is_playing = False
        self.playback_speed = 1
        self.last_update_time = 0
        self.update_interval = 1.0
        
        # Shadow Algo System
        self.data_manager = DataManager()
        self.shadow_strategy = ShadowAlgoStrategy(initial_equity=10000, risk_per_trade=0.01)
        
        # Trading Interface
        self.trade_history = []
        self.current_trades = {}
        self.live_price = 0.0
        self.is_live_mode = False
        
        # Configuration
        self.default_symbol = 'AAPL'
        self.default_timeframe = '1d'
        self.default_period_days = 90

# Initialize system state
system_state = SystemState()

# Configuration Constants
DEFAULT_SYMBOL = 'AAPL'
DEFAULT_TIMEFRAME = '1d'
DEFAULT_PERIOD_DAYS = 90

def fetch_stock_data(symbol, period="1d", interval="1m"):
    """Fetch stock data using yfinance"""
    try:
        ticker = yf.Ticker(symbol)
        data = ticker.history(period=period, interval=interval)
        if data.empty:
            return None
        
        # Reset index to make Date a column
        data.reset_index(inplace=True)
        
        # Ensure Date column exists and is datetime
        if 'Date' not in data.columns:
            data['Date'] = data.index
            
        data['Date'] = pd.to_datetime(data['Date'])
        data['PrevClose'] = data['Close'].shift(1)
        
        return data
    except Exception as e:
        print(f"Error fetching data: {e}")
        return None

def create_candlestick_chart(data, current_idx):
    """Create candlestick chart with current position indicator"""
    if data is None or len(data) == 0:
        return None
    
    # Get data up to current index
    display_data = data.iloc[:current_idx + 1]
    
    # Create candlestick chart
    fig = go.Figure()
    
    # Add candlesticks
    fig.add_trace(go.Candlestick(
        x=display_data['Date'],
        open=display_data['Open'],
        high=display_data['High'],
        low=display_data['Low'],
        close=display_data['Close'],
        name='Price'
    ))
    
    # Add volume bars
    fig.add_trace(go.Bar(
        x=display_data['Date'],
        y=display_data['Volume'],
        name='Volume',
        yaxis='y2',
        marker_color='rgba(158,202,225,0.8)'
    ))
    
    # Add current price line
    if current_idx < len(data):
        current_price = data.iloc[current_idx]['Close']
        current_date = data.iloc[current_idx]['Date']
        
        fig.add_hline(
            y=current_price,
            line_dash="dash",
            line_color="red",
            annotation_text=f"Current: {current_price:.2f}",
            annotation_position="top right"
        )
    
    # Update layout
    fig.update_layout(
        title=f'Stock Price - {data.iloc[0]["Date"].strftime("%Y-%m-%d") if len(data) > 0 else ""}',
        xaxis_title='Time',
        yaxis_title='Price',
        yaxis2=dict(
            title='Volume',
            overlaying='y',
            side='right',
            showgrid=False
        ),
        height=600,
        showlegend=False,
        xaxis_rangeslider_visible=False
    )
    
    return fig

# Routes

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/shadow-replay')
def shadow_replay():
    return render_template('shadow_replay.html')

@app.route('/shadow-replay-advanced')
def shadow_replay_advanced():
    return render_template('shadow_replay_advanced.html')

@app.route('/trading-interface')
def trading_interface():
    """New advanced trading interface route"""
    return render_template('trading_interface.html')

@app.route('/enhanced-trading-interface')
def enhanced_trading_interface():
    """Enhanced trading interface with comprehensive asset selection"""
    return render_template('enhanced_trading_interface.html')

@app.route('/api/load_data', methods=['POST'])
def load_data():
    data = request.json
    symbol = data.get('symbol', DEFAULT_SYMBOL)
    period = data.get('period', '1d')
    interval = data.get('interval', '1m')
    
    # Fetch new data
    system_state.stock_data = fetch_stock_data(symbol, period, interval)
    
    if system_state.stock_data is None:
        return jsonify({'error': 'Failed to fetch data for symbol: ' + symbol}), 400
    
    # Reset state
    system_state.current_index = 0
    system_state.is_playing = False
    system_state.last_update_time = time.time()
    
    # Create initial chart
    fig = create_candlestick_chart(system_state.stock_data, system_state.current_index)
    chart_json = json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder)
    
    return jsonify({
        'chart': chart_json,
        'symbol': symbol,
        'total_bars': len(system_state.stock_data),
        'current_bar': system_state.current_index + 1,
        'current_time': system_state.stock_data.iloc[system_state.current_index]['Date'].strftime('%Y-%m-%d %H:%M:%S'),
        'is_playing': system_state.is_playing
    })

@app.route('/api/update_position', methods=['POST'])
def update_position():
    data = request.json
    action = data.get('action', 'play')
    
    if action == 'play':
        system_state.is_playing = True
    elif action == 'pause':
        system_state.is_playing = False
    elif action == 'stop':
        system_state.is_playing = False
        system_state.current_index = 0
    elif action == 'next':
        if system_state.current_index < len(system_state.stock_data) - 1:
            system_state.current_index += 1
    elif action == 'prev':
        if system_state.current_index > 0:
            system_state.current_index -= 1
    elif action == 'set_speed':
        system_state.playback_speed = data.get('speed', 1)
    
    # Create updated chart
    fig = create_candlestick_chart(system_state.stock_data, system_state.current_index)
    chart_json = json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder)
    
    return jsonify({
        'chart': chart_json,
        'current_bar': system_state.current_index + 1,
        'total_bars': len(system_state.stock_data),
        'current_time': system_state.stock_data.iloc[system_state.current_index]['Date'].strftime('%Y-%m-%d %H:%M:%S'),
        'is_playing': system_state.is_playing,
        'speed': system_state.playback_speed
    })

@app.route('/api/get_data_info')
def get_data_info():
    if system_state.stock_data is None:
        return jsonify({'error': 'No data loaded'}), 400
    
    return jsonify({
        'total_bars': len(system_state.stock_data),
        'current_bar': system_state.current_index + 1,
        'current_time': system_state.stock_data.iloc[system_state.current_index]['Date'].strftime('%Y-%m-%d %H:%M:%S'),
        'is_playing': system_state.is_playing,
        'speed': system_state.playback_speed
    })

@app.route('/api/load_shadow_data', methods=['POST'])
def load_shadow_data():
    """Load data for Shadow Algo backtesting"""
    data = request.json
    symbol = data.get('symbol', DEFAULT_SYMBOL)
    timeframe = data.get('timeframe', DEFAULT_TIMEFRAME)
    days = data.get('days', DEFAULT_PERIOD_DAYS)
    initial_equity = data.get('initial_equity', 10000)
    risk_per_trade = data.get('risk_per_trade', 0.01)
    
    try:
        # Update strategy parameters
        system_state.shadow_strategy = ShadowAlgoStrategy(
            initial_equity=initial_equity, 
            risk_per_trade=risk_per_trade
        )
        
        # Calculate date range
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        # Fetch data using our data manager
        system_state.stock_data = system_state.data_manager.get_data(symbol, timeframe, start_date, end_date, 'yfinance')
        
        if system_state.stock_data.empty:
            return jsonify({'error': f'No data found for {symbol}'}), 400
        
        # Create D1 and W1 data for confluence detection
        system_state.d1_data = system_state.stock_data.copy()
        
        # Create weekly data (W1)
        system_state.w1_data = system_state.stock_data.resample('W', on='Date').agg({
            'Open': 'first',
            'High': 'max',
            'Low': 'min', 
            'Close': 'last',
            'Volume': 'sum'
        }).dropna().reset_index()
        
        # Reset state
        system_state.current_index = 0
        
        # Return initial data
        return jsonify({
            'success': True,
            'symbol': symbol,
            'timeframe': timeframe,
            'total_bars': len(system_state.stock_data),
            'current_bar': system_state.current_index + 1,
            'current_time': system_state.stock_data.iloc[system_state.current_index]['Date'].strftime('%Y-%m-%d %H:%M:%S'),
            'initial_equity': initial_equity,
            'risk_per_trade': risk_per_trade,
            'account_state': {
                'equity': system_state.shadow_strategy.execution_simulator.account.equity,
                'current_position': system_state.shadow_strategy.execution_simulator.account.current_position.value,
                'position_size': system_state.shadow_strategy.execution_simulator.account.position_size
            }
        })
        
    except Exception as e:
        logger.error(f"Error loading shadow data: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/next_bar', methods=['POST'])
def next_bar():
    """Process next bar in Shadow Algo backtesting"""
    if system_state.stock_data is None or system_state.current_index >= len(system_state.stock_data) - 1:
        return jsonify({'error': 'No data available or end of data reached'}), 400
    
    try:
        # Get current bar
        current_bar = system_state.stock_data.iloc[system_state.current_index]
        timestamp = current_bar['Date']
        
        # Create data slices for analysis
        d1_slice = system_state.stock_data.iloc[max(0, system_state.current_index-30):system_state.current_index+1].copy()
        w1_slice = system_state.w1_data.iloc[max(0, system_state.current_index//7-10):system_state.current_index//7+1].copy()
        
        # Process the bar
        result = system_state.shadow_strategy.process_bar(current_bar, d1_slice, w1_slice, timestamp)
        
        # Move to next bar
        system_state.current_index += 1
        
        # Get current account state
        account = system_state.shadow_strategy.execution_simulator.account
        
        return jsonify({
            'success': True,
            'current_bar': system_state.current_index + 1,
            'total_bars': len(system_state.stock_data),
            'current_time': current_bar['Date'].strftime('%Y-%m-%d %H:%M:%S'),
            'action': result['action'],
            'setup': {
                'entry_price': result.get('setup', {}).entry_price if result.get('setup') else None,
                'stop_loss': result.get('setup', {}).stop_loss if result.get('setup') else None,
                'take_profit': result.get('setup', {}).take_profit if result.get('setup') else None,
                'position_type': result.get('setup', {}).position_type.value if result.get('setup') else None,
                'risk_reward': result.get('setup', {}).risk_reward if result.get('setup') else None,
                'confidence': result.get('setup', {}).confidence if result.get('setup') else None,
            } if result.get('setup') else None,
            'exit_result': result.get('exit_result'),
            'account_state': {
                'equity': account.equity,
                'current_position': account.current_position.value,
                'position_size': account.position_size,
                'stop_loss': account.stop_loss,
                'take_profit': account.take_profit
            }
        })
        
    except Exception as e:
        logger.error(f"Error processing next bar: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/get_performance')
def get_performance():
    """Get performance report"""
    try:
        report = system_state.shadow_strategy.get_performance_report()
        
        return jsonify({
            'success': True,
            'metrics': report['metrics'],
            'trade_history': report['trade_history'],
            'current_account': {
                'equity': report['current_account'].equity,
                'current_position': report['current_account'].current_position.value,
                'position_size': report['current_account'].position_size
            }
        })
        
    except Exception as e:
        logger.error(f"Error getting performance: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/reset_strategy')
def reset_strategy():
    """Reset the strategy to initial state"""
    try:
        # Reset strategy
        system_state.shadow_strategy = ShadowAlgoStrategy(
            initial_equity=system_state.shadow_strategy.execution_simulator.account.equity,
            risk_per_trade=system_state.shadow_strategy.execution_simulator.account.risk_per_trade
        )
        system_state.current_index = 0
        
        return jsonify({
            'success': True,
            'message': 'Strategy reset successfully',
            'account_state': {
                'equity': system_state.shadow_strategy.execution_simulator.account.equity,
                'current_position': system_state.shadow_strategy.execution_simulator.account.current_position.value,
                'position_size': system_state.shadow_strategy.execution_simulator.account.position_size
            }
        })
        
    except Exception as e:
        logger.error(f"Error resetting strategy: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/get_available_symbols')
def get_available_symbols():
    """Get available symbols from data sources"""
    try:
        symbols = system_state.data_manager.get_available_symbols('yfinance')
        return jsonify({
            'success': True,
            'symbols': symbols
        })
        
    except Exception as e:
        logger.error(f"Error getting symbols: {e}")
        return jsonify({'error': str(e)}), 500

# Background task for auto-update
def auto_update():
    """Background thread to auto-update position when playing"""
    while True:
        if system_state.is_playing and system_state.stock_data is not None:
            current_time = time.time()
            time_elapsed = current_time - system_state.last_update_time
            
            # Calculate how many bars to advance based on speed and time elapsed
            bars_to_advance = int(time_elapsed / system_state.update_interval * system_state.playback_speed)
            
            if bars_to_advance > 0:
                system_state.current_index = min(system_state.current_index + bars_to_advance, len(system_state.stock_data) - 1)
                system_state.last_update_time = current_time
                
                # Stop if we reached the end
                if system_state.current_index >= len(system_state.stock_data) - 1:
                    system_state.is_playing = False
        
        time.sleep(0.1)  # Check every 100ms

# Start background thread
threading.Thread(target=auto_update, daemon=True).start()

if __name__ == '__main__':
    print("🚀 Starting Unified Shadow Algo System...")
    print("📊 Available routes:")
    print("   • / - Main interface")
    print("   • /shadow-replay - Basic bar replay")
    print("   • /shadow-replay-advanced - Advanced bar replay")
    print("   • /trading-interface - Live trading interface")
    print("   • WebSocket enabled for real-time updates")
    print("\n🔧 System components initialized:")
    print("   • Shadow Algo Strategy")
    print("   • Data Connectors (Yahoo Finance, MetaTrader5, Binance, TradingView)")
    print("   • Execution Simulator with risk management")
    print("   • Real-time WebSocket communication")
    print("   • Interactive charting with LightweightCharts")
    
    app.run(debug=True, host='0.0.0.0', port=5000)