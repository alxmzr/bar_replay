from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import pandas as pd
import plotly.graph_objs as go
import plotly.utils
import json
import yfinance as yf
from datetime import datetime, timedelta
import threading
import time
import logging

# Import our new modules
from shadow_algo_system import ShadowAlgoStrategy
from data_connectors import DataManager

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global variables to store data and state
stock_data = None
d1_data = None
w1_data = None
current_index = 0
is_playing = False
playback_speed = 1
last_update_time = 0
update_interval = 1.0  # seconds

# Initialize Shadow Algo system
data_manager = DataManager()
shadow_strategy = ShadowAlgoStrategy(initial_equity=10000, risk_per_trade=0.01)

# Initialize SocketIO
socketio = SocketIO(app, cors_allowed_origins="*")

# Configuration
DEFAULT_SYMBOL = 'AAPL'
DEFAULT_TIMEFRAME = '1d'
DEFAULT_PERIOD_DAYS = 90

# Global variables for trading interface
trade_history = []
current_trades = {}
live_price = 0.0
is_live_mode = False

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

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/shadow-replay')
def shadow_replay():
    return render_template('shadow_replay.html')

@app.route('/shadow-replay-advanced')
def shadow_replay_advanced():
    return render_template('shadow_replay_advanced.html')

@app.route('/api/load_data', methods=['POST'])
def load_data():
    global stock_data, current_index, is_playing, last_update_time
    
    data = request.json
    symbol = data.get('symbol', 'AAPL')
    period = data.get('period', '1d')
    interval = data.get('interval', '1m')
    
    # Fetch new data
    stock_data = fetch_stock_data(symbol, period, interval)
    
    if stock_data is None:
        return jsonify({'error': 'Failed to fetch data for symbol: ' + symbol}), 400
    
    # Reset state
    current_index = 0
    is_playing = False
    last_update_time = time.time()
    
    # Create initial chart
    fig = create_candlestick_chart(stock_data, current_index)
    chart_json = json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder)
    
    return jsonify({
        'chart': chart_json,
        'symbol': symbol,
        'total_bars': len(stock_data),
        'current_bar': current_index + 1,
        'current_time': stock_data.iloc[current_index]['Date'].strftime('%Y-%m-%d %H:%M:%S'),
        'is_playing': is_playing
    })

@app.route('/api/update_position', methods=['POST'])
def update_position():
    global current_index, is_playing, last_update_time, playback_speed
    
    data = request.json
    action = data.get('action', 'play')
    
    if action == 'play':
        is_playing = True
    elif action == 'pause':
        is_playing = False
    elif action == 'stop':
        is_playing = False
        current_index = 0
    elif action == 'next':
        if current_index < len(stock_data) - 1:
            current_index += 1
    elif action == 'prev':
        if current_index > 0:
            current_index -= 1
    elif action == 'set_speed':
        playback_speed = data.get('speed', 1)
    
    # Create updated chart
    fig = create_candlestick_chart(stock_data, current_index)
    chart_json = json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder)
    
    return jsonify({
        'chart': chart_json,
        'current_bar': current_index + 1,
        'total_bars': len(stock_data),
        'current_time': stock_data.iloc[current_index]['Date'].strftime('%Y-%m-%d %H:%M:%S'),
        'is_playing': is_playing,
        'speed': playback_speed
    })

@app.route('/api/get_data_info')
def get_data_info():
    if stock_data is None:
        return jsonify({'error': 'No data loaded'}), 400
    
    return jsonify({
        'total_bars': len(stock_data),
        'current_bar': current_index + 1,
        'current_time': stock_data.iloc[current_index]['Date'].strftime('%Y-%m-%d %H:%M:%S'),
        'is_playing': is_playing,
        'speed': playback_speed
    })

@app.route('/api/load_shadow_data', methods=['POST'])
def load_shadow_data():
    """Load data for Shadow Algo backtesting"""
    global stock_data, d1_data, w1_data, current_index, shadow_strategy
    
    data = request.json
    symbol = data.get('symbol', DEFAULT_SYMBOL)
    timeframe = data.get('timeframe', DEFAULT_TIMEFRAME)
    days = data.get('days', DEFAULT_PERIOD_DAYS)
    initial_equity = data.get('initial_equity', 10000)
    risk_per_trade = data.get('risk_per_trade', 0.01)
    
    try:
        # Update strategy parameters
        shadow_strategy = ShadowAlgoStrategy(
            initial_equity=initial_equity, 
            risk_per_trade=risk_per_trade
        )
        
        # Calculate date range
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        # Fetch data using our data manager
        stock_data = data_manager.get_data(symbol, timeframe, start_date, end_date, 'yfinance')
        
        if stock_data.empty:
            return jsonify({'error': f'No data found for {symbol}'}), 400
        
        # Create D1 and W1 data for confluence detection
        d1_data = stock_data.copy()
        
        # Create weekly data (W1)
        w1_data = stock_data.resample('W', on='Date').agg({
            'Open': 'first',
            'High': 'max',
            'Low': 'min', 
            'Close': 'last',
            'Volume': 'sum'
        }).dropna().reset_index()
        
        # Reset state
        current_index = 0
        
        # Return initial data
        return jsonify({
            'success': True,
            'symbol': symbol,
            'timeframe': timeframe,
            'total_bars': len(stock_data),
            'current_bar': current_index + 1,
            'current_time': stock_data.iloc[current_index]['Date'].strftime('%Y-%m-%d %H:%M:%S'),
            'initial_equity': initial_equity,
            'risk_per_trade': risk_per_trade,
            'account_state': {
                'equity': shadow_strategy.execution_simulator.account.equity,
                'current_position': shadow_strategy.execution_simulator.account.current_position.value,
                'position_size': shadow_strategy.execution_simulator.account.position_size
            }
        })
        
    except Exception as e:
        logger.error(f"Error loading shadow data: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/next_bar', methods=['POST'])
def next_bar():
    """Process next bar in Shadow Algo backtesting"""
    global current_index, stock_data, d1_data, w1_data, shadow_strategy
    
    if stock_data is None or current_index >= len(stock_data) - 1:
        return jsonify({'error': 'No data available or end of data reached'}), 400
    
    try:
        # Get current bar
        current_bar = stock_data.iloc[current_index]
        timestamp = current_bar['Date']
        
        # Create data slices for analysis
        d1_slice = stock_data.iloc[max(0, current_index-30):current_index+1].copy()
        w1_slice = w1_data.iloc[max(0, current_index//7-10):current_index//7+1].copy()
        
        # Process the bar
        result = shadow_strategy.process_bar(current_bar, d1_slice, w1_slice, timestamp)
        
        # Move to next bar
        current_index += 1
        
        # Get current account state
        account = shadow_strategy.execution_simulator.account
        
        return jsonify({
            'success': True,
            'current_bar': current_index + 1,
            'total_bars': len(stock_data),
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
    global shadow_strategy
    
    try:
        report = shadow_strategy.get_performance_report()
        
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
    global current_index, shadow_strategy
    
    try:
        # Reset strategy
        shadow_strategy = ShadowAlgoStrategy(
            initial_equity=shadow_strategy.execution_simulator.account.equity,
            risk_per_trade=shadow_strategy.execution_simulator.account.risk_per_trade
        )
        current_index = 0
        
        return jsonify({
            'success': True,
            'message': 'Strategy reset successfully',
            'account_state': {
                'equity': shadow_strategy.execution_simulator.account.equity,
                'current_position': shadow_strategy.execution_simulator.account.current_position.value,
                'position_size': shadow_strategy.execution_simulator.account.position_size
            }
        })
        
    except Exception as e:
        logger.error(f"Error resetting strategy: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/get_available_symbols')
def get_available_symbols():
    """Get available symbols from data sources"""
    try:
        symbols = data_manager.get_available_symbols('yfinance')
        return jsonify({
            'success': True,
            'symbols': symbols
        })
        
    except Exception as e:
        logger.error(f"Error getting symbols: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/trading-interface')
def trading_interface():
    """New advanced trading interface route"""
    return render_template('trading_interface.html')

# WebSocket handlers for real-time updates
@socketio.on('connect')
def handle_connect():
    """Handle client connection"""
    logger.info('Client connected')
    emit('connection_status', {'status': 'connected'})
    
    # Send current price if available
    if live_price > 0:
        emit('price_update', {'price': live_price})

@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection"""
    logger.info('Client disconnected')

@socketio.on('subscribe_price')
def handle_subscribe_price(data):
    """Handle price subscription"""
    symbol = data.get('symbol', 'AAPL')
    logger.info(f'Client subscribed to price updates for {symbol}')
    
    # Send current price
    if live_price > 0:
        emit('price_update', {'price': live_price})

@socketio.on('place_trade')
def handle_place_trade(data):
    """Handle trade placement"""
    trade_id = data.get('trade_id')
    trade_type = data.get('type')
    entry_price = data.get('entry_price')
    stop_loss = data.get('stop_loss')
    take_profit = data.get('take_profit')
    
    # Create trade record
    trade = {
        'id': trade_id,
        'type': trade_type,
        'status': 'OPEN',
        'entry_price': entry_price,
        'stop_loss': stop_loss,
        'take_profit': take_profit,
        'timestamp': datetime.now().isoformat(),
        'pnl': 0.0
    }
    
    # Add to trade history
    trade_history.append(trade)
    
    # Broadcast trade update to all clients
    emit('trade_update', trade, broadcast=True)
    
    logger.info(f'Trade placed: {trade_type} at {entry_price}')

@socketio.on('update_trade')
def handle_update_trade(data):
    """Handle trade updates (SL/TP changes)"""
    trade_id = data.get('trade_id')
    stop_loss = data.get('stop_loss')
    take_profit = data.get('take_profit')
    
    # Find and update trade
    for trade in trade_history:
        if trade['id'] == trade_id:
            trade['stop_loss'] = stop_loss
            trade['take_profit'] = take_profit
            
            # Broadcast update
            emit('trade_update', trade, broadcast=True)
            break

@socketio.on('close_trade')
def handle_close_trade(data):
    """Handle trade closure"""
    trade_id = data.get('trade_id')
    exit_price = data.get('exit_price')
    exit_type = data.get('exit_type', 'MANUAL')
    
    # Find and close trade
    for trade in trade_history:
        if trade['id'] == trade_id and trade['status'] == 'OPEN':
            trade['status'] = 'CLOSED'
            trade['exit_price'] = exit_price
            trade['exit_type'] = exit_type
            
            # Calculate P&L
            if trade['type'] == 'BUY':
                trade['pnl'] = exit_price - trade['entry_price']
            else:
                trade['pnl'] = trade['entry_price'] - exit_price
            
            # Broadcast update
            emit('trade_update', trade, broadcast=True)
            
            # Send exit notification
            emit('trade_exit', {
                'trade_id': trade_id,
                'exit_type': exit_type,
                'exit_price': exit_price,
                'pnl': trade['pnl']
            }, broadcast=True)
            
            break

def simulate_live_price_updates():
    """Background thread to simulate live price updates"""
    global live_price, is_live_mode
    
    while True:
        if is_live_mode and stock_data is not None and len(stock_data) > 0:
            # Get current price from latest data
            current_price = stock_data.iloc[-1]['Close']
            
            # Add some random noise to simulate live trading
            import random
            noise = random.uniform(-0.5, 0.5)
            live_price = current_price + noise
            
            # Broadcast price update to all connected clients
            socketio.emit('price_update', {'price': live_price})
            
            # Check for trade exits based on SL/TP
            check_trade_exits(live_price)
        
        time.sleep(1)  # Update every second

def check_trade_exits(current_price):
    """Check if any open trades should be exited"""
    for trade in trade_history:
        if trade['status'] == 'OPEN':
            should_exit = False
            exit_type = ''
            exit_price = current_price
            
            if trade['type'] == 'BUY':
                # Check stop loss
                if current_price <= trade['stop_loss']:
                    should_exit = True
                    exit_type = 'STOP_LOSS'
                # Check take profit
                elif current_price >= trade['take_profit']:
                    should_exit = True
                    exit_type = 'TAKE_PROFIT'
            else:  # SELL
                # Check stop loss
                if current_price >= trade['stop_loss']:
                    should_exit = True
                    exit_type = 'STOP_LOSS'
                # Check take profit
                elif current_price <= trade['take_profit']:
                    should_exit = True
                    exit_type = 'TAKE_PROFIT'
            
            if should_exit:
                # Close the trade
                trade['status'] = 'CLOSED'
                trade['exit_price'] = exit_price
                trade['exit_type'] = exit_type
                
                # Calculate P&L
                if trade['type'] == 'BUY':
                    trade['pnl'] = exit_price - trade['entry_price']
                else:
                    trade['pnl'] = trade['entry_price'] - exit_price
                
                # Broadcast trade update
                socketio.emit('trade_update', trade)
                
                # Send exit notification
                socketio.emit('trade_exit', {
                    'trade_id': trade['id'],
                    'exit_type': exit_type,
                    'exit_price': exit_price,
                    'pnl': trade['pnl']
                })

# Start background threads
threading.Thread(target=simulate_live_price_updates, daemon=True).start()

def auto_update():
    """Background thread to auto-update position when playing"""
    global current_index, is_playing, last_update_time, playback_speed
    
    while True:
        if is_playing and stock_data is not None:
            current_time = time.time()
            time_elapsed = current_time - last_update_time
            
            # Calculate how many bars to advance based on speed and time elapsed
            bars_to_advance = int(time_elapsed / update_interval * playback_speed)
            
            if bars_to_advance > 0:
                current_index = min(current_index + bars_to_advance, len(stock_data) - 1)
                last_update_time = current_time
                
                # Stop if we reached the end
                if current_index >= len(stock_data) - 1:
                    is_playing = False
        
        time.sleep(0.1)  # Check every 100ms

if __name__ == '__main__':
    # Start background thread for auto-updates
    threading.Thread(target=auto_update, daemon=True).start()
    app.run(debug=True, host='0.0.0.0', port=5000)