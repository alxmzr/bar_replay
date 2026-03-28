"""
Bar Replay Service - Точная копия Bar Replay из TradingView
Поддержка множественных источников данных и торговли в реальном времени
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from enum import Enum
import pandas as pd
import numpy as np

# Импорты источников данных
try:
    from tvdatafeed import TvDatafeed, Interval
    TV_DATAFEED_AVAILABLE = True
except ImportError:
    TV_DATAFEED_AVAILABLE = False

try:
    import yfinance as yf
    YAHOO_AVAILABLE = True
except ImportError:
    YAHOO_AVAILABLE = False

try:
    from binance.client import Client as BinanceClient
    BINANCE_AVAILABLE = True
except ImportError:
    BINANCE_AVAILABLE = False

try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
import uvicorn

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Bar Replay Service")
app.mount("/static", StaticFiles(directory="static"), name="static")

# ==================== МОДЕЛИ ДАННЫХ ====================

class DataSource(str, Enum):
    TV_DATAFEED = "tvdatafeed"
    YAHOO = "yahoo"
    BINANCE = "binance"
    METATRADER5 = "metatrader5"

class TimeFrame(str, Enum):
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"

class OrderType(str, Enum):
    BUY = "buy"
    SELL = "sell"

class OrderStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"

class OHLCV(BaseModel):
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float

class Order(BaseModel):
    id: str
    symbol: str
    type: OrderType
    price: float
    size: float
    timestamp: int
    status: OrderStatus = OrderStatus.OPEN
    close_price: Optional[float] = None
    close_timestamp: Optional[int] = None
    pnl: Optional[float] = None

class ReplayState(BaseModel):
    is_playing: bool = False
    current_index: int = 0
    speed: int = 1  # 1x, 2x, 4x, 8x
    total_bars: int = 0

# ==================== МЕНЕДЖЕР ДАННЫХ ====================

class DataManager:
    def __init__(self):
        self.tv_feed = None
        self.binance_client = None
        self.mt5_initialized = False
        if TV_DATAFEED_AVAILABLE:
            try:
                self.tv_feed = TvDatafeed()
            except Exception as e:
                logger.warning(f"TvDatafeed не инициализирован: {e}")
        
        if BINANCE_AVAILABLE:
            try:
                self.binance_client = BinanceClient("", "")
            except Exception as e:
                logger.warning(f"Binance клиент не инициализирован: {e}")
        
        if MT5_AVAILABLE:
            try:
                if mt5.initialize():
                    self.mt5_initialized = True
            except Exception as e:
                logger.warning(f"MetaTrader5 не инициализирован: {e}")

    def get_timeframe_param(self, timeframe: TimeFrame) -> Any:
        """Конвертация таймфрейма в параметры для разных источников"""
        mapping = {
            TimeFrame.M15: {"tv": Interval.in_15_minute, "yahoo": "15m", "binance": "15m", "mt5": mt5.TIMEFRAME_M15},
            TimeFrame.M30: {"tv": Interval.in_30_minute, "yahoo": "30m", "binance": "30m", "mt5": mt5.TIMEFRAME_M30},
            TimeFrame.H1: {"tv": Interval.in_1_hour, "yahoo": "1h", "binance": "1h", "mt5": mt5.TIMEFRAME_H1},
            TimeFrame.H4: {"tv": Interval.in_4_hour, "yahoo": "4h", "binance": "4h", "mt5": mt5.TIMEFRAME_H4},
            TimeFrame.D1: {"tv": Interval.in_daily, "yahoo": "1d", "binance": "1d", "mt5": mt5.TIMEFRAME_D1},
        }
        return mapping.get(timeframe, {})

    async def fetch_data(self, source: DataSource, symbol: str, timeframe: TimeFrame, 
                        start_date: datetime, end_date: datetime) -> List[OHLCV]:
        """Получение исторических данных из указанного источника"""
        tf_params = self.get_timeframe_param(timeframe)
        
        try:
            if source == DataSource.TV_DATAFEED:
                if not TV_DATAFEED_AVAILABLE or not self.tv_feed:
                    raise HTTPException(status_code=400, detail="TvDatafeed недоступен")
                
                data = self.tv_feed.get_hist(
                    symbol=symbol,
                    exchange="NASDAQ",  # Можно сделать настраиваемым
                    interval=tf_params["tv"],
                    n_bars=5000
                )
                
                if data is None or data.empty:
                    return []
                
                data = data.dropna()
                bars = []
                for idx, row in data.iterrows():
                    bars.append(OHLCV(
                        timestamp=int(idx.timestamp()),
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row["vol"]) if "vol" in row else 0.0
                    ))
                return bars

            elif source == DataSource.YAHOO:
                if not YAHOO_AVAILABLE:
                    raise HTTPException(status_code=400, detail="yfinance недоступен")
                
                ticker = yf.Ticker(symbol)
                data = ticker.history(start=start_date, end=end_date, interval=tf_params["yahoo"])
                
                if data.empty:
                    return []
                
                bars = []
                for idx, row in data.iterrows():
                    bars.append(OHLCV(
                        timestamp=int(idx.timestamp()),
                        open=float(row["Open"]),
                        high=float(row["High"]),
                        low=float(row["Low"]),
                        close=float(row["Close"]),
                        volume=float(row["Volume"]) if "Volume" in row else 0.0
                    ))
                return bars

            elif source == DataSource.BINANCE:
                if not BINANCE_AVAILABLE or not self.binance_client:
                    raise HTTPException(status_code=400, detail="Binance клиент недоступен")
                
                klines = self.binance_client.get_historical_klines(
                    symbol=symbol,
                    interval=tf_params["binance"],
                    start_str=start_date.strftime("%d %b %Y"),
                    end_str=end_date.strftime("%d %b %Y")
                )
                
                bars = []
                for k in klines:
                    bars.append(OHLCV(
                        timestamp=k[0] // 1000,
                        open=float(k[1]),
                        high=float(k[2]),
                        low=float(k[3]),
                        close=float(k[4]),
                        volume=float(k[5])
                    ))
                return bars

            elif source == DataSource.METATRADER5:
                if not MT5_AVAILABLE or not self.mt5_initialized:
                    raise HTTPException(status_code=400, detail="MetaTrader5 недоступен")
                
                rates = mt5.copy_rates_range(
                    symbol,
                    tf_params["mt5"],
                    start_date,
                    end_date
                )
                
                if rates is None or len(rates) == 0:
                    return []
                
                bars = []
                for rate in rates:
                    bars.append(OHLCV(
                        timestamp=int(rate["time"]),
                        open=float(rate["open"]),
                        high=float(rate["high"]),
                        low=float(rate["low"]),
                        close=float(rate["close"]),
                        volume=float(rate["tick_volume"])
                    ))
                return bars

        except Exception as e:
            logger.error(f"Ошибка получения данных от {source}: {e}")
            raise HTTPException(status_code=500, detail=f"Ошибка источника данных: {str(e)}")
        
        return []

# ==================== РЕПЛЕЙ ДВИЖОК ====================

class ReplayEngine:
    def __init__(self, data_manager: DataManager):
        self.data_manager = data_manager
        self.sessions: Dict[str, Dict] = {}

    async def create_session(self, session_id: str, source: DataSource, symbol: str, 
                            timeframe: TimeFrame, start_date: datetime, end_date: datetime) -> Dict:
        """Создание новой сессии реплея"""
        bars = await self.data_manager.fetch_data(source, symbol, timeframe, start_date, end_date)
        
        if not bars:
            raise HTTPException(status_code=404, detail="Данные не найдены")
        
        self.sessions[session_id] = {
            "bars": [bar.dict() for bar in bars],
            "current_index": 0,
            "is_playing": False,
            "speed": 1,
            "symbol": symbol,
            "timeframe": timeframe.value,
            "source": source.value,
            "orders": [],
            "balance": 10000.0,
            "equity": 10000.0
        }
        
        return self.sessions[session_id]

    def get_current_bar(self, session_id: str) -> Optional[Dict]:
        """Получение текущего бара"""
        if session_id not in self.sessions:
            return None
        
        session = self.sessions[session_id]
        if session["current_index"] >= len(session["bars"]):
            return None
        
        return session["bars"][session["current_index"]]

    def step_forward(self, session_id: str, steps: int = 1) -> Optional[Dict]:
        """Перемещение вперед на указанное количество баров"""
        if session_id not in self.sessions:
            return None
        
        session = self.sessions[session_id]
        session["current_index"] = min(session["current_index"] + steps, len(session["bars"]) - 1)
        
        # Обновление PnL открытых ордеров
        current_bar = self.get_current_bar(session_id)
        if current_bar:
            self._update_orders_pnl(session_id, current_bar["close"])
        
        return self.get_current_bar(session_id)

    def _update_orders_pnl(self, session_id: str, current_price: float):
        """Обновление PnL открытых ордеров"""
        session = self.sessions[session_id]
        equity = session["balance"]
        
        for order in session["orders"]:
            if order["status"] == "open":
                if order["type"] == "buy":
                    pnl = (current_price - order["price"]) * order["size"]
                else:
                    pnl = (order["price"] - current_price) * order["size"]
                
                order["pnl"] = pnl
        
        # Пересчет эквити
        total_pnl = sum(o.get("pnl", 0) or 0 for o in session["orders"] if o["status"] == "open")
        session["equity"] = session["balance"] + total_pnl

    def place_order(self, session_id: str, order_type: OrderType, size: float) -> Optional[Order]:
        """Размещение ордера"""
        if session_id not in self.sessions:
            return None
        
        current_bar = self.get_current_bar(session_id)
        if not current_bar:
            return None
        
        session = self.sessions[session_id]
        order_id = f"order_{len(session['orders'])}_{datetime.now().timestamp()}"
        
        order = {
            "id": order_id,
            "symbol": session["symbol"],
            "type": order_type.value,
            "price": current_bar["close"],
            "size": size,
            "timestamp": current_bar["timestamp"],
            "status": "open",
            "close_price": None,
            "close_timestamp": None,
            "pnl": 0.0
        }
        
        session["orders"].append(order)
        return Order(**order)

    def close_order(self, session_id: str, order_id: str) -> Optional[Order]:
        """Закрытие ордера"""
        if session_id not in self.sessions:
            return None
        
        current_bar = self.get_current_bar(session_id)
        if not current_bar:
            return None
        
        session = self.sessions[session_id]
        
        for order in session["orders"]:
            if order["id"] == order_id and order["status"] == "open":
                order["status"] = "closed"
                order["close_price"] = current_bar["close"]
                order["close_timestamp"] = current_bar["timestamp"]
                
                # Расчет финального PnL
                if order["type"] == "buy":
                    pnl = (order["close_price"] - order["price"]) * order["size"]
                else:
                    pnl = (order["price"] - order["close_price"]) * order["size"]
                
                order["pnl"] = pnl
                session["balance"] += pnl
                
                return Order(**order)
        
        return None

    def get_session_state(self, session_id: str) -> Optional[Dict]:
        """Получение состояния сессии"""
        if session_id not in self.sessions:
            return None
        
        session = self.sessions[session_id]
        return {
            "current_index": session["current_index"],
            "total_bars": len(session["bars"]),
            "is_playing": session["is_playing"],
            "speed": session["speed"],
            "symbol": session["symbol"],
            "timeframe": session["timeframe"],
            "balance": session["balance"],
            "equity": session["equity"],
            "orders_count": len([o for o in session["orders"] if o["status"] == "open"]),
            "closed_orders_count": len([o for o in session["orders"] if o["status"] == "closed"])
        }

# ==================== FASTAPI ПРИЛОЖЕНИЕ ====================

data_manager = DataManager()
replay_engine = ReplayEngine(data_manager)

@app.get("/", response_class=HTMLResponse)
async def root():
    """Главная страница"""
    with open("templates/replay.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@app.post("/api/session/create")
async def create_session(source: str, symbol: str, timeframe: str, 
                        start_date: str, end_date: str):
    """Создание новой сессии реплея"""
    session_id = f"{source}_{symbol}_{timeframe}_{datetime.now().timestamp()}"
    
    try:
        source_enum = DataSource(source)
        timeframe_enum = TimeFrame(timeframe)
        start = datetime.fromisoformat(start_date)
        end = datetime.fromisoformat(end_date)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Неверные параметры: {e}")
    
    session = await replay_engine.create_session(
        session_id, source_enum, symbol, timeframe_enum, start, end
    )
    
    return {"session_id": session_id, "bars_count": len(session["bars"])}

@app.get("/api/session/{session_id}/state")
async def get_session_state(session_id: str):
    """Получение состояния сессии"""
    state = replay_engine.get_session_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    return state

@app.get("/api/session/{session_id}/bars")
async def get_bars(session_id: str, limit: int = 100, offset: int = 0):
    """Получение баров"""
    if session_id not in replay_engine.sessions:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    
    session = replay_engine.sessions[session_id]
    bars = session["bars"][offset:offset+limit]
    return {"bars": bars, "total": len(session["bars"])}

@app.post("/api/session/{session_id}/step")
async def step_forward(session_id: str, steps: int = 1):
    """Шаг вперед"""
    bar = replay_engine.step_forward(session_id, steps)
    if not bar:
        raise HTTPException(status_code=404, detail="Сессия не найдена или конец данных")
    return {"bar": bar, "state": replay_engine.get_session_state(session_id)}

@app.post("/api/session/{session_id}/order")
async def place_order(session_id: str, type: str, size: float):
    """Размещение ордера"""
    try:
        order_type = OrderType(type)
    except ValueError:
        raise HTTPException(status_code=400, detail="Неверный тип ордера")
    
    order = replay_engine.place_order(session_id, order_type, size)
    if not order:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    return {"order": order}

@app.post("/api/session/{session_id}/order/{order_id}/close")
async def close_order(session_id: str, order_id: str):
    """Закрытие ордера"""
    order = replay_engine.close_order(session_id, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Ордер не найден")
    return {"order": order}

@app.get("/api/session/{session_id}/orders")
async def get_orders(session_id: str):
    """Получение всех ордеров"""
    if session_id not in replay_engine.sessions:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    
    session = replay_engine.sessions[session_id]
    return {"orders": session["orders"]}

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket для стриминга данных в реальном времени"""
    await websocket.accept()
    
    if session_id not in replay_engine.sessions:
        await websocket.close()
        return
    
    try:
        while True:
            # Отправка текущего состояния
            state = replay_engine.get_session_state(session_id)
            current_bar = replay_engine.get_current_bar(session_id)
            
            message = {
                "type": "update",
                "state": state,
                "current_bar": current_bar,
                "orders": replay_engine.sessions[session_id]["orders"]
            }
            
            await websocket.send_json(message)
            
            # Проверка режима воспроизведения
            session = replay_engine.sessions[session_id]
            if session["is_playing"]:
                await asyncio.sleep(1.0 / session["speed"])
                replay_engine.step_forward(session_id, 1)
            else:
                await asyncio.sleep(0.5)
                
    except WebSocketDisconnect:
        logger.info(f"WebSocket отключен: {session_id}")
    except Exception as e:
        logger.error(f"Ошибка WebSocket: {e}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
