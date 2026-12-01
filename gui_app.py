# -*- coding: utf-8 -*-
"""
GUI для CryptoBot — вкладки, плечо, время сделки, сканер аномалий.
"""

import threading
import traceback
import colorsys
import pandas as pd  # type: ignore
import customtkinter as ctk

from btc_analyzer import (
    get_data, add_indicators, score_direction, combine_timeframes,
    calc_sl_tp, calc_position, calc_expected_profit, calc_recommended_leverage,
    COINS, TIMEFRAME_PAIRS, RISK_REWARD_OPTIONS,
    DEFAULT_DEPOSIT, CANDLES_LIMIT, RISK_PER_TRADE_PCT,
    UNCLEAR_LOW, UNCLEAR_HIGH
)

THEMES = {
    "dark": {
        "bg": "#0f1115", "panel": "#1a1d24", "panel2": "#23272f",
        "accent": "#3b82f6", "accent_hv": "#2563eb", "text": "#e5e7eb",
        "muted": "#9ca3af", "green": "#22c55e", "red": "#ef4444",
        "yellow": "#f59e0b", "rainbow_bg": "#0f1115",
        "card_green": "#0f2a1a", "card_red": "#2a0f10", "card_yellow": "#2a1f0a",
        "tab_inactive": "#1a1d24"
    },
    "light": {
        "bg": "#f3f4f6", "panel": "#ffffff", "panel2": "#e5e7eb",
        "accent": "#2563eb", "accent_hv": "#1d4ed8", "text": "#111827",
        "muted": "#6b7280", "green": "#16a34a", "red": "#dc2626",
        "yellow": "#d97706", "rainbow_bg": "#f3f4f6",
        "card_green": "#dcfce7", "card_red": "#fee2e2", "card_yellow": "#fef3c7",
        "tab_inactive": "#e5e7eb"
    },
}

def hsv_to_hex(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return "#{:02x}{:02x}{:02x}".format(int(r * 255), int(g * 255), int(b * 255))

class AnimatedBorder(ctk.CTkCanvas):
    def __init__(self, parent, thickness=3, speed=0.004, saturation=0.85, brightness=1.0, bg_color="#0f1115"):
        super().__init__(parent, highlightthickness=0, bd=0, bg=bg_color)
        self.thickness = thickness
        self.speed = speed
        self.saturation = saturation
        self.brightness = brightness
        self.hue_offset = 0.0
        self._running = True
        self._segments = []
        self._build_segments()
        self._animate()

    def _build_segments(self):
        self.delete("all")
        self._segments = []
        w = self.winfo_width() or 1
        h = self.winfo_height() or 1
        t = self.thickness
        n = 80
        if w < t * 2 or h < t * 2: return
        for i in range(n):
            self._segments.append(self.create_line(i * w / n, t/2, (i + 1) * w / n, t/2, width=t))
        for i in range(n):
            self._segments.append(self.create_line(w - t / 2, i * h / n, w - t / 2, (i + 1) * h / n, width=t))
        for i in range(n):
            self._segments.append(self.create_line(w - i * w / n, h - t/2, w - (i + 1) * w / n, h - t/2, width=t))
        for i in range(n):
            self._segments.append(self.create_line(t / 2, h - i * h / n, t / 2, h - (i + 1) * h / n, width=t))

    def _animate(self):
        if not self._running: return
        total = len(self._segments)
        if total == 0:
            self.after(30, self._animate)
            return
        for idx, seg in enumerate(self._segments):
            hue = (idx / total + self.hue_offset) % 1.0
            try:
                self.itemconfig(seg, fill=hsv_to_hex(hue, self.saturation, self.brightness))
            except Exception:
                pass
        self.hue_offset = (self.hue_offset + self.speed) % 1.0
        self.after(30, self._animate)

    def set_bg(self, color): self.configure(bg=color)

class GradientTabButton(ctk.CTkFrame):
    def __init__(self, parent, text, command, width=250, height=40):
        super().__init__(parent, fg_color="transparent", width=width, height=height)
        self.pack_propagate(False)
        self.command = command
        self.is_active = False
        self.text = text
        self.btn_frame = ctk.CTkFrame(self, corner_radius=8)
        self.btn_frame.pack(fill="both", expand=True)
        self.border = AnimatedBorder(self.btn_frame, thickness=2, bg_color="#1a1d24")
        self.border.pack(fill="both", expand=True)
        self.lbl = ctk.CTkLabel(self.border, text=text, font=ctk.CTkFont(size=14, weight="bold"))
        self.lbl.place(relx=0.5, rely=0.5, anchor="center")
        for w in (self, self.btn_frame, self.border, self.lbl):
            w.bind("<Button-1>", self._on_click)
        self.border.bind("<Configure>", lambda e: self.border._build_segments())

    def _on_click(self, event): self.command(self.text)

    def set_active(self, active, bg_color, text_color):
        self.is_active = active
        self.btn_frame.configure(fg_color=bg_color)
        self.border.set_bg(bg_color)
        if active:
            self.border._running = True
            self.lbl.configure(text_color=text_color)
        else:
            self.border.delete("all")
            self.border._running = False
            self.border._segments = []
            self.lbl.configure(text_color=text_color)

class StatCard(ctk.CTkFrame):
    def __init__(self, parent, title, value="—", subtitle=""):
        super().__init__(parent, corner_radius=14)
        self.grid_columnconfigure(0, weight=1)
        self.title_lbl = ctk.CTkLabel(self, text=title, font=ctk.CTkFont(size=11, weight="bold"))
        self.title_lbl.grid(row=0, column=0, padx=14, pady=(12, 2), sticky="w")
        self.value_lbl = ctk.CTkLabel(self, text=value, font=ctk.CTkFont(size=22, weight="bold"), anchor="w")
        self.value_lbl.grid(row=1, column=0, padx=14, pady=(0, 2), sticky="w")
        self.sub_lbl = ctk.CTkLabel(self, text=subtitle, font=ctk.CTkFont(size=11), anchor="w")
        self.sub_lbl.grid(row=2, column=0, padx=14, pady=(0, 12), sticky="w")

    def update(self, value=None, subtitle=None, value_color=None, bg=None, title_color=None, sub_color=None):
        if value is not None: self.value_lbl.configure(text=value)
        if subtitle is not None: self.sub_lbl.configure(text=subtitle)
        if value_color: self.value_lbl.configure(text_color=value_color)
        if bg: self.configure(fg_color=bg)
        if title_color: self.title_lbl.configure(text_color=title_color)
        if sub_color: self.sub_lbl.configure(text_color=sub_color)

class ProbabilityBar(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        labels = ctk.CTkFrame(self, fg_color="transparent")
        labels.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        labels.grid_columnconfigure(0, weight=1)
        labels.grid_columnconfigure(1, weight=1)
        self.up_lbl = ctk.CTkLabel(labels, text="▲ ВВЕРХ  —%", font=ctk.CTkFont(size=14, weight="bold"), anchor="w")
        self.up_lbl.grid(row=0, column=0, sticky="w")
        self.down_lbl = ctk.CTkLabel(labels, text="▼ ВНИЗ  —%", font=ctk.CTkFont(size=14, weight="bold"), anchor="e")
        self.down_lbl.grid(row=0, column=1, sticky="e")
        self.bar = ctk.CTkFrame(self, height=18, fg_color="transparent", corner_radius=9)
        self.bar.grid(row=1, column=0, sticky="ew")
        self.bar.grid_columnconfigure(0, weight=1)
        self.bar.grid_columnconfigure(1, weight=1)
        self.seg_up = ctk.CTkFrame(self.bar, height=18, corner_radius=9, fg_color="#22c55e")
        self.seg_up.grid(row=0, column=0, sticky="nsew", padx=(0, 2))
        self.seg_down = ctk.CTkFrame(self.bar, height=18, corner_radius=9, fg_color="#ef4444")
        self.seg_down.grid(row=0, column=1, sticky="nsew", padx=(2, 0))

    def set_values(self, up_pct, down_pct, color_up, color_down, text_up, text_down):
        self.up_lbl.configure(text=text_up, text_color=color_up)
        self.down_lbl.configure(text=text_down, text_color=color_down)
        total = max(up_pct + down_pct, 1)
        self.bar.grid_columnconfigure(0, weight=int(up_pct * 100 / total) or 1)
        self.bar.grid_columnconfigure(1, weight=int(down_pct * 100 / total) or 1)
        self.seg_up.configure(fg_color=color_up)
        self.seg_down.configure(fg_color=color_down)

class CryptoBotApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.current_theme = "dark"
        self.active_tab = "Торговые сигналы"
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.title("CryptoBot — Анализ")
        self.geometry("1180x900")
        self.minsize(1000, 850)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._build_header()
        self._build_custom_tabs()
        self._build_content_area()
        self._apply_theme()

    def color(self, key): return THEMES[self.current_theme][key]

    def _build_header(self):
        self.header = ctk.CTkFrame(self, fg_color="transparent")
        self.header.grid(row=0, column=0, padx=24, pady=(20, 6), sticky="ew")
        self.header.grid_columnconfigure(0, weight=1)
        self.title_lbl = ctk.CTkLabel(self.header, text="CRYPTO TECHNICAL ANALYZER", font=ctk.CTkFont(size=26, weight="bold"))
        self.title_lbl.grid(row=0, column=0, sticky="w")
        self.subtitle_lbl = ctk.CTkLabel(self.header, text="Анализ · Управление риском", font=ctk.CTkFont(size=13))
        self.subtitle_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))
        self.theme_btn = ctk.CTkButton(self.header, text="🌙 Тёмная", width=130, height=36, font=ctk.CTkFont(size=13, weight="bold"), corner_radius=10, command=self._toggle_theme)
        self.theme_btn.grid(row=0, column=1, rowspan=2, sticky="e")

    def _build_custom_tabs(self):
        self.tabs_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.tabs_frame.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="w")
        self.tab_signals = GradientTabButton(self.tabs_frame, "Торговые сигналы", self._switch_tab, width=250, height=40)
        self.tab_signals.pack(side="left", padx=(0, 10))
        self.tab_growth = GradientTabButton(self.tabs_frame, "Разгон депозита", self._switch_tab, width=250, height=40)
        self.tab_growth.pack(side="left")

    def _switch_tab(self, tab_name):
        self.active_tab = tab_name
        self._apply_theme()
        if tab_name == "Торговые сигналы":
            self.signals_frame.grid(row=0, column=0, sticky="nsew")
            self.growth_frame.grid_forget()
        else:
            self.signals_frame.grid_forget()
            self.growth_frame.grid(row=0, column=0, sticky="nsew")

    def _build_content_area(self):
        self.content_host = ctk.CTkFrame(self, fg_color="transparent")
        self.content_host.grid(row=2, column=0, padx=20, pady=(0, 20), sticky="nsew")
        self.content_host.grid_columnconfigure(0, weight=1)
        self.content_host.grid_rowconfigure(0, weight=1)
        self.rainbow = AnimatedBorder(self.content_host, thickness=3, speed=0.0035, saturation=0.85, brightness=1.0)
        self.rainbow.grid(row=0, column=0, sticky="nsew")
        self.rainbow.bind("<Configure>", lambda e: self.rainbow._build_segments())
        self.inner_content = ctk.CTkFrame(self.content_host, fg_color="transparent")
        self.inner_content.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")
        self.inner_content.grid_columnconfigure(0, weight=1)
        self.inner_content.grid_rowconfigure(0, weight=1)
        self.signals_frame = ctk.CTkFrame(self.inner_content, fg_color="transparent")
        self.signals_frame.grid_columnconfigure(0, weight=1)
        self.signals_frame.grid_rowconfigure(3, weight=1)
        self.growth_frame = ctk.CTkFrame(self.inner_content, fg_color="transparent")
        self._build_signals_ui(self.signals_frame)
        self._build_growth_ui(self.growth_frame)
        self._switch_tab("Торговые сигналы")

    def _build_signals_ui(self, parent):
        self.settings_frame = ctk.CTkFrame(parent, corner_radius=14)
        self.settings_frame.grid(row=0, column=0, padx=10, pady=(10, 6), sticky="ew")
        for i in range(5): self.settings_frame.grid_columnconfigure(i, weight=1)
        
        self.lbl_coin = ctk.CTkLabel(self.settings_frame, text="Монета", font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_coin.grid(row=0, column=0, padx=10, pady=(14, 4), sticky="w")
        coin_values = [f"{pair[1]} ({pair[0]})" for pair in COINS.values()]
        self.coin_menu = ctk.CTkOptionMenu(self.settings_frame, values=coin_values, width=180, font=ctk.CTkFont(size=13))
        self.coin_menu.set(coin_values[0])
        self.coin_menu.grid(row=1, column=0, padx=10, pady=(0, 14), sticky="ew")

        self.lbl_tf = ctk.CTkLabel(self.settings_frame, text="Таймфреймы", font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_tf.grid(row=0, column=1, padx=10, pady=(14, 4), sticky="w")
        tf_values = [f"{pair[2]}" for pair in TIMEFRAME_PAIRS.values()]
        self.tf_menu = ctk.CTkOptionMenu(self.settings_frame, values=tf_values, width=200, font=ctk.CTkFont(size=13))
        self.tf_menu.set(tf_values[1])
        self.tf_menu.grid(row=1, column=1, padx=10, pady=(0, 14), sticky="ew")

        self.lbl_rr = ctk.CTkLabel(self.settings_frame, text="Риск / прибыль", font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_rr.grid(row=0, column=2, padx=10, pady=(14, 4), sticky="w")
        rr_values = [f"1 : {v}" for v in RISK_REWARD_OPTIONS.values()]
        self.rr_menu = ctk.CTkOptionMenu(self.settings_frame, values=rr_values, width=180, font=ctk.CTkFont(size=13))
        self.rr_menu.set("1 : 2.0")
        self.rr_menu.grid(row=1, column=2, padx=10, pady=(0, 14), sticky="ew")

        self.lbl_dep = ctk.CTkLabel(self.settings_frame, text="Депозит ($)", font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_dep.grid(row=0, column=3, padx=10, pady=(14, 4), sticky="w")
        self.deposit_entry = ctk.CTkEntry(self.settings_frame, width=180, placeholder_text="например 1000", font=ctk.CTkFont(size=13))
        self.deposit_entry.insert(0, str(int(DEFAULT_DEPOSIT)))
        self.deposit_entry.grid(row=1, column=3, padx=10, pady=(0, 14), sticky="ew")

        self.lbl_lev = ctk.CTkLabel(self.settings_frame, text="Плечо (x)", font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_lev.grid(row=0, column=4, padx=10, pady=(14, 4), sticky="w")
        self.leverage_entry = ctk.CTkEntry(self.settings_frame, width=180, placeholder_text="например 10", font=ctk.CTkFont(size=13))
        self.leverage_entry.insert(0, "10")
        self.leverage_entry.grid(row=1, column=4, padx=10, pady=(0, 14), sticky="ew")

        self.analyze_btn = ctk.CTkButton(self.settings_frame, text="🔍  АНАЛИЗИРОВАТЬ", font=ctk.CTkFont(size=15, weight="bold"), height=46, corner_radius=10, command=self.on_analyze)
        self.analyze_btn.grid(row=2, column=0, columnspan=5, padx=12, pady=(0, 16), sticky="ew")

        self.cards_top = ctk.CTkFrame(parent, fg_color="transparent")
        self.cards_top.grid(row=1, column=0, padx=10, pady=(4, 6), sticky="ew")
        for i in range(5): self.cards_top.grid_columnconfigure(i, weight=1)
        
        self.card_price = StatCard(self.cards_top, "ЦЕНА", "$—")
        self.card_price.grid(row=0, column=0, padx=(0, 4), sticky="nsew")
        self.card_side = StatCard(self.cards_top, "НАПРАВЛЕНИЕ", "—")
        self.card_side.grid(row=0, column=1, padx=4, sticky="nsew")
        self.card_prob = StatCard(self.cards_top, "ВЕРОЯТНОСТЬ", "—%")
        self.card_prob.grid(row=0, column=2, padx=4, sticky="nsew")
        self.card_lev = StatCard(self.cards_top, "РЕКОМЕНД. ПЛЕЧО", "—x")
        self.card_lev.grid(row=0, column=3, padx=4, sticky="nsew")
        self.card_profit = StatCard(self.cards_top, "ОЖИДАЕМАЯ ПРИБЫЛЬ", "$—")
        self.card_profit.grid(row=0, column=4, padx=(4, 0), sticky="nsew")

        self.cards_bottom = ctk.CTkFrame(parent, fg_color="transparent")
        self.cards_bottom.grid(row=2, column=0, padx=10, pady=(4, 6), sticky="ew")
        for i in range(2): self.cards_bottom.grid_columnconfigure(i, weight=1)
        self.card_sl = StatCard(self.cards_bottom, "СТОП-ЛОСС (SL)", "$—")
        self.card_sl.grid(row=0, column=0, padx=(0, 6), sticky="nsew")
        self.card_tp = StatCard(self.cards_bottom, "ТЕЙК-ПРОФИТ (TP)", "$—")
        self.card_tp.grid(row=0, column=1, padx=(6, 0), sticky="nsew")

        self.prob_container = ctk.CTkFrame(parent, corner_radius=14)
        self.prob_container.grid(row=3, column=0, padx=10, pady=(4, 10), sticky="ew")
        self.prob_container.grid_columnconfigure(0, weight=1)
        self.prob_bar = ProbabilityBar(self.prob_container)
        self.prob_bar.grid(row=0, column=0, padx=16, pady=(12, 6), sticky="ew")
        self.status_lbl = ctk.CTkLabel(self.prob_container, text="готов к работе", font=ctk.CTkFont(size=12))
        self.status_lbl.grid(row=1, column=0, padx=16, pady=(0, 12), sticky="w")

    def _build_growth_ui(self, parent):
        header = ctk.CTkLabel(parent, text="🚀 СКАНЕР АНОМАЛИЙ (Разгон)", font=ctk.CTkFont(size=18, weight="bold"))
        header.pack(pady=(20, 5))
        
        desc = ctk.CTkLabel(
            parent, 
            text="Поиск монет с резким всплеском объёма и движения цены.\n"
                 "Это НЕ сигнал к покупке. Это список того, на что стоит посмотреть вручную.",
            font=ctk.CTkFont(size=12), justify="center"
        )
        desc.pack(pady=(0, 15))
        self.growth_desc = desc

        btn_frame = ctk.CTkFrame(parent, fg_color="transparent")
        btn_frame.pack(pady=10)
        
        self.growth_btn_vol = ctk.CTkButton(
            btn_frame, text="🔥 Всплеск объёма (x3+)", font=ctk.CTkFont(size=14, weight="bold"),
            height=40, command=self.on_scan_volume
        )
        self.growth_btn_vol.pack(side="left", padx=10)
        
        self.growth_btn_gain = ctk.CTkButton(
            btn_frame, text="📈 Топ движения (24ч)", font=ctk.CTkFont(size=14, weight="bold"),
            height=40, command=self.on_scan_gainers
        )
        self.growth_btn_gain.pack(side="left", padx=10)

        self.growth_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(family="Consolas", size=13))
        self.growth_text.pack(fill="both", expand=True, padx=20, pady=(10, 20))
        self.growth_text.insert("end", "Выберите тип сканирования выше.\n\n"
                                       "⚠️ Внимание: 'Разгон депозита' — это стратегия с высоким риском.\n"
                                       "Используйте только на демо-счёте или средствами, которые готовы потерять.")

    def _apply_theme(self):
        c = THEMES[self.current_theme]
        self.configure(fg_color=c["bg"])
        self.title_lbl.configure(text_color=c["accent"])
        self.subtitle_lbl.configure(text_color=c["muted"])
        self.theme_btn.configure(fg_color=c["panel2"], hover_color=c["accent"], text_color=c["text"], text=("🌙 Тёмная" if self.current_theme == "dark" else "☀️ Светлая"))
        self.rainbow.set_bg(c["rainbow_bg"])
        is_signals = self.active_tab == "Торговые сигналы"
        self.tab_signals.set_active(is_signals, c["tab_inactive"] if not is_signals else c["panel"], c["text"] if not is_signals else "#ffffff")
        self.tab_growth.set_active(not is_signals, c["tab_inactive"] if is_signals else c["panel"], c["text"] if is_signals else "#ffffff")
        self.settings_frame.configure(fg_color=c["panel"])
        for lbl in (self.lbl_coin, self.lbl_tf, self.lbl_rr, self.lbl_dep, self.lbl_lev): lbl.configure(text_color=c["muted"])
        for menu in (self.coin_menu, self.tf_menu, self.rr_menu):
            menu.configure(fg_color=c["panel2"], button_color=c["accent"], button_hover_color=c["accent_hv"], dropdown_fg_color=c["panel2"], text_color=c["text"])
        self.deposit_entry.configure(fg_color=c["panel2"], text_color=c["text"])
        self.leverage_entry.configure(fg_color=c["panel2"], text_color=c["text"])
        self.analyze_btn.configure(fg_color=c["accent"], hover_color=c["accent_hv"], text_color="#ffffff")
        for card in (self.card_price, self.card_side, self.card_prob, self.card_lev, self.card_profit, self.card_sl, self.card_tp):
            card.update(bg=c["panel"], title_color=c["muted"], value_color=c["text"], sub_color=c["muted"])
        self.prob_container.configure(fg_color=c["panel"])
        self.status_lbl.configure(text_color=c["muted"])
        self.prob_bar.set_values(50, 50, c["muted"], c["muted"], "▲ ВВЕРХ  —%", "▼ ВНИЗ  —%")
        self.growth_text.configure(fg_color=c["panel"], text_color=c["text"])
        self.growth_btn_vol.configure(fg_color=c["accent"], hover_color=c["accent_hv"])
        self.growth_btn_gain.configure(fg_color=c["accent"], hover_color=c["accent_hv"])
        self.growth_desc.configure(text_color=c["muted"])

    def _toggle_theme(self):
        self.current_theme = "light" if self.current_theme == "dark" else "dark"
        ctk.set_appearance_mode(self.current_theme)
        self._apply_theme()

    def on_analyze(self):
        self.analyze_btn.configure(state="disabled", text="⏳  ЗАГРУЗКА...")
        self.status_lbl.configure(text="загрузка данных...", text_color=self.color("yellow"))
        threading.Thread(target=self._run_analysis, daemon=True).start()

    def _run_analysis(self):
        try:
            coin_text = self.coin_menu.get()
            symbols = [f"{pair[1]} ({pair[0]})" for pair in COINS.values()]
            symbol = list(COINS.values())[symbols.index(coin_text)][0]
            
            tf_text = self.tf_menu.get()
            tf_labels = [f"{p[2]}" for p in TIMEFRAME_PAIRS.values()]
            tf1, tf2, tf_label = list(TIMEFRAME_PAIRS.values())[tf_labels.index(tf_text)]
            
            risk_reward = float(self.rr_menu.get().split(":")[1].strip())
            deposit = float(self.deposit_entry.get())
            user_leverage = float(self.leverage_entry.get())

            df1 = add_indicators(get_data(symbol, tf1, CANDLES_LIMIT)).dropna()
            df2 = add_indicators(get_data(symbol, tf2, CANDLES_LIMIT)).dropna()
            up1, down1, _, last1 = score_direction(df1)
            up2, down2, _, last2 = score_direction(df2)
            up_pct, down_pct = combine_timeframes(up1, up2)
            
            last_main = last2 if tf2 in ('1h', '4h') else last1
            price, atr = float(last_main['close']), float(last_main['atr'])
            atr_pct = atr / price * 100
            
            sl, tp, side, _, _ = calc_sl_tp(last_main, up_pct, risk_reward)
            profit = calc_expected_profit(deposit, RISK_PER_TRADE_PCT, price, sl, tp) if side != "WAIT" else 0
            rec_lev, rec_lev_desc = calc_recommended_leverage(atr_pct)

            time_est = ""
            if side != "WAIT":
                candles_needed = abs(tp - price) / (atr * 0.7) if atr > 0 else 0
                if tf2 == '30m':
                    mins = candles_needed * 30
                    time_est = f"~{int(mins)} мин." if mins < 60 else f"~{mins/60:.1f} ч."
                elif tf2 == '1h':
                    time_est = f"~{candles_needed:.1f} ч."
                elif tf2 == '4h':
                    time_est = f"~{candles_needed * 4 / 24:.1f} дн."

            self.after(0, lambda: self._show_result(
                up_pct, down_pct, price, tf_label, symbol, profit, sl, tp, user_leverage, rec_lev, rec_lev_desc, time_est
            ))
        except Exception as e:
            self.after(0, lambda: self.status_lbl.configure(text=f"Ошибка: {e}", text_color=self.color("red")))
        finally:
            self.after(0, lambda: self.analyze_btn.configure(state="normal", text="🔍  АНАЛИЗИРОВАТЬ"))

    def _show_result(self, up_pct, down_pct, price, tf_label, symbol, profit, sl, tp, user_lev, rec_lev, rec_lev_desc, time_est):
        c = THEMES[self.current_theme]
        self.card_price.update(value=f"${price:,.2f}", subtitle=f"{symbol} · {tf_label}", bg=c["panel"])
        unclear = UNCLEAR_LOW <= up_pct <= UNCLEAR_HIGH

        lev_color, lev_bg = c["text"], c["panel"]
        if user_lev > rec_lev * 1.5:
            lev_color, lev_bg = c["red"], c["card_red"]
            lev_desc_sub = f"ОПАСНО! >> {rec_lev}x"
        elif user_lev < rec_lev * 0.5:
            lev_color, lev_bg = c["yellow"], c["card_yellow"]
            lev_desc_sub = f"Мало. Можно {rec_lev}x"
        else:
            lev_color, lev_bg = c["green"], c["card_green"]
            lev_desc_sub = f"Безопасно"
        self.card_lev.update(value=f"{rec_lev}x", subtitle=lev_desc_sub, value_color=lev_color, bg=lev_bg)

        if unclear:
            side_text, side_color, side_bg = "ЖДАТЬ", c["yellow"], c["card_yellow"]
            profit_text, profit_sub, profit_bg, profit_color = "—", "нет сделки", c["card_yellow"], c["yellow"]
            sl_text, tp_text, sl_color, tp_color = f"${sl:,.2f}", f"${tp:,.2f}", c["muted"], c["muted"]
            sl_bg, tp_bg = c["panel"], c["panel"]
        elif up_pct >= 55:
            side_text, side_color, side_bg = "LONG", c["green"], c["card_green"]
            profit_text, profit_sub, profit_bg, profit_color = f"+${profit:,.2f}", f"~{time_est}", c["card_green"], c["green"]
            sl_text, sl_color = f"${sl:,.2f}", c["red"]
            tp_text, tp_color = f"${tp:,.2f}", c["green"]
            sl_bg, tp_bg = c["card_red"], c["card_green"]
        else:
            side_text, side_color, side_bg = "SHORT", c["red"], c["card_red"]
            profit_text, profit_sub, profit_bg, profit_color = f"+${profit:,.2f}", f"~{time_est}", c["card_red"], c["red"]
            sl_text, sl_color = f"${sl:,.2f}", c["red"]
            tp_text, tp_color = f"${tp:,.2f}", c["green"]
            sl_bg, tp_bg = c["card_red"], c["card_green"]

        self.card_side.update(value=side_text, subtitle=f"вход ${price:,.2f}", value_color=side_color, bg=side_bg)
        self.card_prob.update(value=f"{max(up_pct, down_pct)}%", subtitle="вверх" if up_pct >= down_pct else "вниз", value_color=side_color, bg=side_bg)
        self.card_profit.update(value=profit_text, subtitle=profit_sub, value_color=profit_color, bg=profit_bg)
        self.card_sl.update(value=sl_text, subtitle="стоп", value_color=sl_color, bg=sl_bg)
        self.card_tp.update(value=tp_text, subtitle="тейк", value_color=tp_color, bg=tp_bg)

        color_up = c["muted"] if unclear else c["green"]
        color_down = c["muted"] if unclear else c["red"]
        self.prob_bar.set_values(up_pct, down_pct, color_up, color_down, f"▲ ВВЕРХ  {up_pct}%", f"▼ ВНИЗ  {down_pct}%")
        self.status_lbl.configure(text="готово" if not unclear else "рынок непонятен", text_color=side_color)

    def on_scan_volume(self):
        self.growth_btn_vol.configure(state="disabled", text="⏳ СКАНИРУЕМ...")
        self.growth_btn_gain.configure(state="disabled")
        self.growth_text.delete("1.0", "end")
        self.growth_text.insert("end", "Ищем аномалии объёма в топ-20 парах USDT...\n\n")
        threading.Thread(target=self._scan_volume_worker, daemon=True).start()

    def _scan_volume_worker(self):
        try:
            import ccxt
            exchange = ccxt.binance()
            tickers = exchange.fetch_tickers()
            usdt = {k: v for k, v in tickers.items() if k.endswith('/USDT') and v.get('quoteVolume') and v['quoteVolume'] > 5_000_000}
            top = sorted(usdt.items(), key=lambda x: x[1]['quoteVolume'], reverse=True)[:20]
            results = []
            for sym, tick in top:
                try:
                    ohlcv = exchange.fetch_ohlcv(sym, '15m', limit=25)
                    df = pd.DataFrame(ohlcv, columns=['ts','o','h','l','c','v'])
                    avg = df['v'].iloc[:-1].mean()
                    last = df['v'].iloc[-1]
                    if avg > 0 and last > avg * 3:
                        chg = tick['percentage']
                        results.append(f"🔥 {sym:<15} | Объём x{last/avg:.1f} | Цена {chg:+.2f}%")
                except:
                    pass
            text = "\n".join(results) if results else "Аномалий объёма (x3+) в топ-20 не найдено. Рынок спокоен."
            if results:
                text += "\n\n" + "="*50 + "\n📋 Проверьте график. Если рост объёма сопровождается пробоем уровня — возможно движение."
            self.after(0, lambda: self._show_growth_result(text))
        except Exception as e:
            self.after(0, lambda: self._show_growth_result(f"Ошибка: {e}"))
        finally:
            self.after(0, lambda: self._reset_growth_buttons())

    def on_scan_gainers(self):
        self.growth_btn_vol.configure(state="disabled")
        self.growth_btn_gain.configure(state="disabled", text="⏳ СКАНИРУЕМ...")
        self.growth_text.delete("1.0", "end")
        self.growth_text.insert("end", "Ищем монеты с максимальным движением за 24 часа...\n\n")
        threading.Thread(target=self._scan_gainers_worker, daemon=True).start()

    def _scan_gainers_worker(self):
        try:
            import ccxt
            exchange = ccxt.binance()
            tickers = exchange.fetch_tickers()
            usdt = {k: v for k, v in tickers.items() if k.endswith('/USDT') and v.get('quoteVolume') and v['quoteVolume'] > 5_000_000 and v.get('percentage') is not None}
            sorted_t = sorted(usdt.items(), key=lambda x: abs(x[1]['percentage']), reverse=True)[:10]
            results = []
            for sym, tick in sorted_t:
                chg = tick['percentage']
                vol = tick['quoteVolume'] / 1_000_000
                emoji = "🟢" if chg > 0 else "🔴"
                results.append(f"{emoji} {sym:<15} | {chg:+.2f}% | Объём ${vol:.0f}M")
            text = "\n".join(results)
            text += "\n\n" + "="*50 + "\n📋 Резкие движения часто откатываются — не входите без стопа."
            self.after(0, lambda: self._show_growth_result(text))
        except Exception as e:
            self.after(0, lambda: self._show_growth_result(f"Ошибка: {e}"))
        finally:
            self.after(0, lambda: self._reset_growth_buttons())

    def _show_growth_result(self, text):
        self.growth_text.delete("1.0", "end")
        self.growth_text.insert("end", text)

    def _reset_growth_buttons(self):
        self.growth_btn_vol.configure(state="normal", text="🔥 Всплеск объёма (x3+)")
        self.growth_btn_gain.configure(state="normal", text="📈 Топ движения (24ч)")

if __name__ == "__main__":
    app = CryptoBotApp()
    app.mainloop()