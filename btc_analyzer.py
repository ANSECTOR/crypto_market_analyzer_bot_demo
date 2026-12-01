# -*- coding: utf-8 -*-
"""
Логика анализа CryptoBot.
"""

import ccxt  # type: ignore
import pandas as pd  # type: ignore
import pandas_ta as ta  # type: ignore

COINS = {
    '1': ('BTC/USDT', 'Bitcoin'),
    '2': ('ETH/USDT', 'Ethereum'),
    '3': ('SOL/USDT', 'Solana'),
    '4': ('BNB/USDT', 'Binance Coin'),
    '5': ('XRP/USDT', 'Ripple'),
}
DEFAULT_COIN = 'BTC/USDT'

TIMEFRAME_PAIRS = {
    '1': ('15m', '30m', '15м + 30м (Краткосрочные: скальпинг)'),
    '2': ('30m', '1h',  '30м + 1ч (Умеренные: интрадей)'),
    '3': ('1h',  '4h',  '1ч + 4ч (Долгосрочные: свинг)'),
}
DEFAULT_TF_PAIR = '2'

CANDLES_LIMIT = 200

WEIGHT_RSI_STRONG   = 2
WEIGHT_RSI_WEAK     = 1
WEIGHT_MACD_CROSS   = 2
WEIGHT_MACD_TREND   = 1
WEIGHT_EMA_STRONG   = 2
WEIGHT_EMA_WEAK     = 1
WEIGHT_BB           = 1
WEIGHT_STOCH_STRONG = 2
WEIGHT_STOCH_WEAK   = 1
WEIGHT_OBV          = 1

RSI_OVERSOLD   = 30
RSI_OVERBOUGHT = 70
STOCH_OVERSOLD   = 20
STOCH_OVERBOUGHT = 80

LONG_THRESHOLD  = 55
SHORT_THRESHOLD = 45
UNCLEAR_LOW  = 45
UNCLEAR_HIGH = 55

SL_ATR_MULTIPLIER = 2.8

DEFAULT_RISK_REWARD = 2.0
RISK_REWARD_OPTIONS = {
    '1': 1.5, '2': 2.0, '3': 2.5, '4': 3.0, '5': 4.0, '6': 5.0, '7': 10.0
}

DEFAULT_DEPOSIT = 100.0
RISK_PER_TRADE_PCT = 1.0
STRONG_SIGNAL = 70
MEDIUM_SIGNAL = 60

def get_data(symbol='BTC/USDT', timeframe='15m', limit=200):
    exchange = ccxt.binance()
    ohlcv = exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
    df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    return df

def _find_col(columns, prefix):
    matches = [c for c in columns if str(c).startswith(prefix)]
    if not matches: raise KeyError(f"Нет колонки '{prefix}'")
    return matches[0]

def add_indicators(df):
    df = df.copy()
    rsi_series = ta.rsi(df['close'], length=14)
    if rsi_series is not None: df['rsi'] = rsi_series
    macd = ta.macd(df['close'])
    if macd is not None: df['macd_hist'] = macd[_find_col(macd.columns, 'MACDh')]
    
    ema9 = ta.ema(df['close'], length=9)
    ema21 = ta.ema(df['close'], length=21)
    ema50 = ta.ema(df['close'], length=50)
    if ema9 is not None: df['ema_9'] = ema9
    if ema21 is not None: df['ema_21'] = ema21
    if ema50 is not None: df['ema_50'] = ema50
    
    bb = ta.bbands(df['close'], length=20)
    if bb is not None:
        df['bb_lower'] = bb[_find_col(bb.columns, 'BBL')]
        df['bb_upper'] = bb[_find_col(bb.columns, 'BBU')]
        
    atr_series = ta.atr(df['high'], df['low'], df['close'], length=14)
    if atr_series is not None: df['atr'] = atr_series
    
    stoch = ta.stoch(df['high'], df['low'], df['close'])
    if stoch is not None:
        df['stoch_k'] = stoch[_find_col(stoch.columns, 'STOCHk')]
        df['stoch_d'] = stoch[_find_col(stoch.columns, 'STOCHd')]
        
    obv_series = ta.obv(df['close'], df['volume'])
    if obv_series is not None:
        df['obv'] = obv_series
        obv_ema = ta.ema(df['obv'], length=20)
        if obv_ema is not None: df['obv_ema'] = obv_ema
    return df

def score_direction(df):
    last = df.iloc[-1]
    prev = df.iloc[-2]
    bull, bear, signals = 0, 0, []

    rsi = float(last['rsi'])
    if rsi < RSI_OVERSOLD:
        bull += WEIGHT_RSI_STRONG; signals.append(f"RSI {rsi:.1f} перепродан (↑)")
    elif rsi > RSI_OVERBOUGHT:
        bear += WEIGHT_RSI_STRONG; signals.append(f"RSI {rsi:.1f} перекуплен (↓)")
    elif rsi < 50:
        bear += WEIGHT_RSI_WEAK; signals.append(f"RSI {rsi:.1f} слабость (↓)")
    else:
        bull += WEIGHT_RSI_WEAK; signals.append(f"RSI {rsi:.1f} сила (↑)")

    macd_now, macd_prev = float(last['macd_hist']), float(prev['macd_hist'])
    if macd_now > 0 and macd_prev <= 0:
        bull += WEIGHT_MACD_CROSS; signals.append("MACD бычье пересечение (↑)")
    elif macd_now < 0 and macd_prev >= 0:
        bear += WEIGHT_MACD_CROSS; signals.append("MACD медвежье пересечение (↓)")
    elif macd_now > 0: bull += WEIGHT_MACD_TREND
    else: bear += WEIGHT_MACD_TREND

    ema9, ema21, ema50 = float(last['ema_9']), float(last['ema_21']), float(last['ema_50'])
    if ema9 > ema21 and ema21 > ema50:
        bull += WEIGHT_EMA_STRONG; signals.append("EMA тренд вверх (↑)")
    elif ema9 < ema21 and ema21 < ema50:
        bear += WEIGHT_EMA_STRONG; signals.append("EMA тренд вниз (↓)")
    elif ema9 > ema21: bull += WEIGHT_EMA_WEAK
    else: bear += WEIGHT_EMA_WEAK

    price = float(last['close'])
    if price < float(last['bb_lower']):
        bull += WEIGHT_BB; signals.append("Цена ниже BB (↑)")
    elif price > float(last['bb_upper']):
        bear += WEIGHT_BB; signals.append("Цена выше BB (↓)")

    k, d = float(last['stoch_k']), float(last['stoch_d'])
    if k < STOCH_OVERSOLD and k > d:
        bull += WEIGHT_STOCH_STRONG; signals.append("Stoch перепродан (↑)")
    elif k > STOCH_OVERBOUGHT and k < d:
        bear += WEIGHT_STOCH_STRONG; signals.append("Stoch перекуплен (↓)")

    if float(last['obv']) > float(last['obv_ema']):
        bull += WEIGHT_OBV; signals.append("OBV объем растет (↑)")
    else:
        bear += WEIGHT_OBV

    total = bull + bear
    up_pct = int(round(bull / total * 100)) if total else 50
    return up_pct, 100 - up_pct, signals, last

def combine_timeframes(up1, up2):
    combined = int(round(up1 * 0.4 + up2 * 0.6))
    return combined, 100 - combined

def calc_sl_tp(last, up_pct, risk_reward):
    price = float(last['close'])
    atr = float(last['atr'])
    
    if up_pct >= LONG_THRESHOLD:
        sl = price - (atr * SL_ATR_MULTIPLIER)
        tp = price + (atr * SL_ATR_MULTIPLIER * risk_reward)
        side = "LONG"
    elif up_pct <= SHORT_THRESHOLD:
        sl = price + (atr * SL_ATR_MULTIPLIER)
        tp = price - (atr * SL_ATR_MULTIPLIER * risk_reward)
        side = "SHORT"
    else:
        sl, tp, side = price, price, "WAIT"
    return round(sl, 2), round(tp, 2), side, atr, SL_ATR_MULTIPLIER

def calc_position(deposit, risk_pct, entry, stop):
    risk_amount = deposit * risk_pct / 100.0
    stop_distance = abs(entry - stop)
    if stop_distance == 0: return 0.0, 0.0, 0.0
    size = risk_amount / stop_distance 
    return risk_amount, size, size * entry

def calc_expected_profit(deposit, risk_pct, entry, stop, take):
    risk_amount = deposit * risk_pct / 100.0
    stop_dist = abs(entry - stop)
    if stop_dist == 0: return 0.0
    return risk_amount * (abs(take - entry) / stop_dist)

def calc_recommended_leverage(atr_pct):
    if atr_pct > 4.0: return 2.0, "Очень высокая волатильность"
    elif atr_pct > 2.5: return 3.0, "Высокая волатильность"
    elif atr_pct > 1.5: return 5.0, "Средняя волатильность"
    elif atr_pct > 0.8: return 10.0, "Нормальная волатильность"
    else: return 15.0, "Низкая волатильность"