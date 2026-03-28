# Advanced Trading Interface - Shadow Algo System

A comprehensive trading interface that implements cascading lists, interactive charts, and real-time trading functionality with the Shadow Algo strategy system.

## Features

### 🎯 Core Functionality
- **Full-Screen Mode**: Chart and table occupy all browser space
- **Shadow Lines**: Thin dashed lines at 0%, 50%, 100% from server data
- **Live Price Updates**: Real-time price updates every second via WebSocket
- **Drag-and-Drop Setup**: Interactive trade setup with visual feedback
- **Confirm Order Protection**: Trades only execute after explicit confirmation

### 📊 Interactive Chart
- **LightweightCharts Integration**: High-performance charting library
- **Shadow Level Visualization**: Upper/lower shadow and range zone indicators
- **Trade Line Markers**: Visual entry, SL, and TP lines
- **Exit Markers**: Arrows/icons showing trade exit points
- **Real-time Updates**: Live price streaming and trade execution

### 📈 Trade Management
- **Real-time Table**: Automatically updating trade history table
- **Visual Indicators**: 
  - BUY trades in green, SELL trades in red
  - OPEN positions highlighted with blue "bubbles"
  - P&L updates in real-time
- **Risk Management**: Automatic position sizing based on equity and risk per trade
- **Trade Lifecycle**: Complete tracking from setup to exit

### 🔄 Real-time Features
- **WebSocket Communication**: Live price updates and trade notifications
- **Auto SL/TP Monitoring**: Automatic trade exits based on stop loss/take profit
- **Live P&L Updates**: Real-time profit and loss calculations
- **Performance Metrics**: Win rate, total P&L, and other key statistics

## Architecture

### Backend (Python/Flask)
- **Flask Web Server**: RESTful API endpoints
- **SocketIO**: Real-time WebSocket communication
- **Shadow Algo System**: Core trading strategy logic
- **Data Connectors**: Multiple data source integration (Yahoo Finance, etc.)
- **Execution Simulator**: Trade execution and risk management

### Frontend (HTML/CSS/JavaScript)
- **LightweightCharts**: Professional charting library
- **SocketIO Client**: Real-time WebSocket client
- **Responsive Design**: Full-screen layout with mobile support
- **Interactive UI**: Drag-and-drop trade setup and management

## Installation

### Prerequisites
- Python 3.8+
- Node.js (for development)

### Setup

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd bar_replay
   ```

2. **Install Python dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the application**
   ```bash
   python app.py
   ```

4. **Access the interface**
   - Open browser to `http://localhost:5000/trading-interface`

## Usage

### Basic Workflow

1. **Load Data**: Click "Load Data" to fetch market data
2. **Setup Trade**: Click "BUY SETUP" to create a trade setup
3. **Adjust Setup**: Drag the red line to adjust SL and lot size
4. **Confirm Trade**: Click "Confirm Order" to place the trade
5. **Monitor**: Watch real-time P&L and trade status updates
6. **Exit**: Trades auto-exit at SL/TP or can be manually closed

### Key Controls

- **Playback Controls**: Play/Pause/Stop for backtesting
- **Speed Control**: 0.5x to 5x playback speed
- **Trade Management**: Setup, adjust, and confirm trades
- **Real-time Updates**: Live price and P&L monitoring

### Chart Features

- **Shadow Levels**: Visual indicators for support/resistance
- **Trade Lines**: Entry, SL, and TP visualization
- **Exit Markers**: Arrows showing trade exit points
- **Crosshair**: Precise price and time information

### Table Features

- **Real-time Updates**: Live trade status and P&L
- **Visual Status**: Color-coded trade types and statuses
- **Performance Metrics**: Win rate and total P&L tracking
- **Trade History**: Complete audit trail of all trades

## API Endpoints

### REST API
- `POST /api/load_shadow_data` - Load market data for backtesting
- `POST /api/next_bar` - Process next bar in backtesting
- `GET /api/get_performance` - Get performance metrics
- `GET /api/reset_strategy` - Reset strategy state

### WebSocket Events
- `price_update` - Real-time price updates
- `trade_update` - Trade status and P&L updates
- `trade_exit` - Trade exit notifications
- `connection_status` - WebSocket connection status

## Configuration

### Strategy Parameters
- **Initial Equity**: Starting account balance (default: $10,000)
- **Risk per Trade**: Risk percentage per trade (default: 1%)
- **Risk/Reward Ratio**: Target R:R for trades (default: 2:1)
- **Minimum Confidence**: Minimum setup confidence (default: 70%)

### Data Sources
- **Yahoo Finance**: Default market data provider
- **Symbol Support**: Major stocks, ETFs, and indices
- **Timeframes**: 1m to 1d intervals
- **Historical Range**: Configurable lookback period

## Technical Details

### Shadow Algo Strategy
The system implements a sophisticated shadow detection algorithm that:
- Identifies upper and lower shadows in price action
- Detects confluence between daily and weekly timeframes
- Generates trade setups based on shadow levels
- Implements proper risk management and position sizing

### Data Flow
1. **Data Fetching**: Market data from configured sources
2. **Shadow Detection**: Algorithmic identification of key levels
3. **Setup Generation**: Trade opportunity identification
4. **Execution**: Trade placement and management
5. **Monitoring**: Real-time P&L and exit condition tracking

### Performance
- **Chart Rendering**: Optimized for 60fps smooth updates
- **WebSocket Efficiency**: Minimal latency real-time updates
- **Memory Management**: Efficient data handling for large datasets
- **Responsive Design**: Works on desktop and mobile devices

## Development

### Adding New Features
1. **Backend**: Add new API endpoints in `app.py`
2. **Frontend**: Extend JavaScript in `templates/trading_interface.html`
3. **Styling**: Update CSS variables and styles
4. **Testing**: Test WebSocket and REST API functionality

### Customization
- **Chart Themes**: Modify CSS variables for different color schemes
- **Trade Logic**: Extend shadow detection algorithms
- **Data Sources**: Add new market data connectors
- **UI Components**: Enhance table and chart interactions

## Troubleshooting

### Common Issues
- **WebSocket Connection**: Check firewall and network settings
- **Data Loading**: Verify internet connection and symbol availability
- **Chart Performance**: Reduce data range for better performance
- **Trade Execution**: Ensure proper risk management settings

### Debug Mode
Enable debug mode in `app.py` for detailed logging:
```python
app.run(debug=True, host='0.0.0.0', port=5000)
```

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

For support and questions:
- Check the troubleshooting section
- Review the API documentation
- Examine the example implementations
- Submit issues on the project repository

## Contributing

Contributions are welcome! Please:
1. Follow the existing code style
2. Add tests for new features
3. Update documentation as needed
4. Submit pull requests with clear descriptions

---

**Note**: This is a sophisticated trading system. Always test thoroughly before using with real capital. The Shadow Algo strategy is for educational purposes and may not be suitable for all trading styles.