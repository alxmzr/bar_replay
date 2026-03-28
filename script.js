const chart = LightweightCharts.createChart(document.getElementById('chart'), {
    layout: { backgroundColor: '#131722', textColor: '#d1d4dc' },
    grid: { vertLines: { color: '#262b3e' }, horzLines: { color: '#262b3e' } },
});

const candleSeries = chart.addCandlestickSeries({
    upColor: '#26a69a', downColor: '#ef5350', borderVisible: false,
    wickUpColor: '#26a69a', wickDownColor: '#ef5350',
});

// Хранилище для линий уровней, чтобы обновлять их, а не плодить новые
let shadowLines = [];

function clearShadowLines() {
    shadowLines.forEach(line => candleSeries.removePriceLine(line));
    shadowLines = [];
}

function drawShadowLevels(levels) {
    clearShadowLines(); // Очищаем старые уровни перед отрисовкой новых

    const createLine = (price, title, color) => {
        const line = candleSeries.createPriceLine({
            price: price,
            color: color,
            lineWidth: 1,
            lineStyle: LightweightCharts.LineStyle.Dashed,
            axisLabelVisible: true,
            title: title,
        });
        shadowLines.push(line);
    };

    // Отрисовка уровней верхней тени (D1/W1)
    if (levels.upper) {
        createLine(levels.upper["0%"], 'High (0%)', '#ff5252');
        createLine(levels.upper["50%"], 'Mid (50%)', '#ffb74d');
        createLine(levels.upper["100%"], 'Base (100%)', '#f48fb1');
    }
}

// РАБОТА С WEBSOCKET
const socket = io();

socket.on('market_update', (data) => {
    console.log("New data received:", data);
    
    // Обновляем уровни Shadow Algo
    drawShadowLevels(data.levels);
    
    // Обновляем последнюю свечу (Real-time тики)
    // candleSeries.update({ time: Date.now()/1000, value: data.price });
});