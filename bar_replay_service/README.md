# Bar Replay Service - Точная копия Bar Replay из TradingView

Сервис для бэктестинга торговых стратегий с возможностью воспроизведения исторических данных и торговли в реальном времени.

## Возможности

✅ **Множественные источники данных:**
- TvDatafeed (TradingView)
- Yahoo Finance
- Binance
- MetaTrader 5

✅ **Таймфреймы:**
- 15 минут (M15)
- 30 минут (M30)
- 1 час (H1)
- 4 часа (H4)
- 1 день (D1)

✅ **Функционал Bar Replay:**
- Пошаговое перемещение по барам
- Воспроизведение с регулируемой скоростью (0.5x, 1x, 2x, 4x, 8x)
- Пауза/Продолжение
- Прогресс-бар

✅ **Торговля в реальном времени:**
- Открытие BUY/SELL ордеров
- Закрытие позиций
- Отслеживание PnL в реальном времени
- Статистика по сделкам

✅ **Интерфейс:**
- График на основе Lightweight Charts (как в TradingView)
- Панель управления
- Список открытых позиций
- Статистика счета

## Установка

```bash
# Перейдите в директорию сервиса
cd bar_replay_service

# Установите зависимости
pip install -r requirements.txt

# Или установите только базовые пакеты (без источников данных)
pip install fastapi uvicorn[standard] websockets pandas numpy pydantic
```

## Запуск

```bash
python main.py
```

Сервер запустится на `http://localhost:8000`

## Использование

1. Откройте браузер и перейдите на `http://localhost:8000`
2. Выберите источник данных (Yahoo Finance, Binance и т.д.)
3. Введите символ (например, `AAPL`, `BTCUSDT`, `EURUSD`)
4. Выберите таймфрейм (15m, 30m, 1h, 4h, 1d)
5. Укажите диапазон дат
6. Нажмите **"Загрузить данные"**
7. Используйте кнопки управления для навигации:
   - ⏮ / ⏪ - Назад
   - ▶ Play - Воспроизведение
   - ⏩ / ⏭ - Вперед
8. Открывайте позиции кнопками **BUY** / **SELL**
9. Закрывайте позиции кнопкой **"Закрыть"**

## API Endpoints

### Создание сессии
```
POST /api/session/create?source=yahoo&symbol=AAPL&timeframe=1h&start_date=2024-01-01T00:00:00&end_date=2024-01-31T23:59:59
```

### Получение состояния сессии
```
GET /api/session/{session_id}/state
```

### Получение баров
```
GET /api/session/{session_id}/bars?limit=100&offset=0
```

### Шаг вперед
```
POST /api/session/{session_id}/step?steps=1
```

### Разместить ордер
```
POST /api/session/{session_id}/order?type=buy&size=1
```

### Закрыть ордер
```
POST /api/session/{session_id}/order/{order_id}/close
```

### Получить все ордера
```
GET /api/session/{session_id}/orders
```

### WebSocket для стриминга
```
WS /ws/{session_id}
```

## Структура проекта

```
bar_replay_service/
├── main.py                 # Основной сервер FastAPI
├── requirements.txt        # Зависимости
├── README.md              # Документация
├── templates/
│   └── replay.html        # HTML интерфейс
└── static/                # Статические файлы
```

## Примеры символов

- **Yahoo Finance:** `AAPL`, `GOOGL`, `MSFT`, `EURUSD=X`, `BTC-USD`
- **Binance:** `BTCUSDT`, `ETHUSDT`, `BNBUSDT`
- **MetaTrader 5:** `EURUSD`, `GBPUSD`, `XAUUSD`
- **TvDatafeed:** `AAPL`, `TSLA`, `SPY`

## Особенности

- **Асинхронная архитектура** - высокая производительность
- **WebSocket стриминг** - обновление данных в реальном времени
- **Lightweight Charts** - профессиональный график как в TradingView
- **Расширяемость** - легко добавить новые источники данных

## Требования

- Python 3.8+
- Доступ к интернету (для загрузки данных)
- Для MetaTrader 5: установленный терминал MT5

## Лицензия

MIT License
