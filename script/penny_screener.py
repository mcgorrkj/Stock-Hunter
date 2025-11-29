import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import feedparser
import nltk
from nltk.sentiment.vader import SentimentIntensityAnalyzer
from datetime import datetime, timedelta

# --- CONFIGURATION ---
st.set_page_config(layout="wide", page_title="Easy Stock Hunter", page_icon="🎯")

# --- CSS FOR STYLING ---
st.markdown("""
<style>
    .metric-card {
        background-color: #262730;
        padding: 15px;
        border-radius: 10px;
        border: 1px solid #464b5c;
        margin-bottom: 10px;
    }
    .stMetric {
        background-color: transparent !important;
    }
    /* Make the dataframe headers stand out */
    thead tr th:first-child { display:none }
    tbody th { display:none }
    
    .sentiment-card {
        background-color: #262730;
        border: 1px solid #464b5c; 
        border-radius: 10px; 
        padding: 15px; 
        margin-bottom: 20px;
    }
</style>
""", unsafe_allow_html=True)

# --- PRE-DEFINED TICKER LISTS (FOR DISCOVERY) ---
SECTOR_LISTS = {
    "🔥 Trending / High Volume": [
        "SNDL", "MULN", "ZOM", "IDEX", "CEI", "FCEL", "OCGN", "GTE", "BNGO", "DNN", 
        "MVIS", "XELA", "BBIG", "NAK", "PROG", "ANY", "CLOV", "WISH", "SWN", "TELL"
    ],
    "🧬 Biotech & Health": [
        "OCGN", "BNGO", "CTXR", "TNXP", "JAGX", "SENS", "ACRX", "ATOS", "IBRX", 
        "SESN", "TXMD", "ASRT", "CRBP", "SELB"
    ],
    "⚡ Energy & EV": [
        "FCEL", "GTE", "PED", "UEC", "UUUU", "DNN", "NEXT", "FOLO", "NKLA", 
        "WKHS", "RIDE", "SOLO", "PLUG", "CBAT"
    ],
    "💻 Tech & AI": [
        "MVIS", "KOSS", "BB", "INUV", "UAVS", "MARK", "WIMI", "VERI", "LAZR", 
        "VLDR", "POWW", "INTZ"
    ],
    "🪙 Crypto & Blockchain": [
        "SOS", "EBON", "BTBT", "MIGI", "BITF", "HIVE", "HUT", "RIOT", "MARA", "ANY"
    ]
}

# --- NLTK SETUP (SENTIMENT) ---
@st.cache_resource
def setup_nltk():
    try:
        nltk.data.find('sentiment/vader_lexicon.zip')
    except LookupError:
        nltk.download('vader_lexicon', quiet=True)
    return SentimentIntensityAnalyzer()

analyzer = setup_nltk()

# --- HELPER FUNCTIONS: TECHNICAL ---

@st.cache_data(ttl=300)
def fetch_stock_data(tickers):
    """Fetches summary data for a list of tickers to be used in the screener."""
    data = []
    try:
        # Download 6 months of data for better MA/MACD accuracy
        df_hist = yf.download(tickers, period="6mo", group_by='ticker', auto_adjust=True, threads=True)
    except Exception as e:
        st.error(f"Error fetching data: {e}")
        return pd.DataFrame()

    for ticker in tickers:
        try:
            # Handle Single Ticker vs Multi Ticker Structure
            if len(tickers) == 1:
                hist = df_hist
            else:
                # Check if ticker exists in columns (handling delisted stocks)
                if ticker not in df_hist.columns:
                    continue
                hist = df_hist[ticker]
            
            if hist.empty:
                continue
                
            # Get latest close and volume
            current_price = hist['Close'].iloc[-1]
            volume = hist['Volume'].iloc[-1]
            prev_close = hist['Close'].iloc[-2]
            
            # ---------------------------
            # INDICATOR CALCULATIONS
            # ---------------------------
            
            # 1. RSI (14)
            delta = hist['Close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))
            current_rsi = rsi.iloc[-1]

            # 2. Moving Averages
            sma_50 = hist['Close'].rolling(window=50).mean().iloc[-1]
            sma_20 = hist['Close'].rolling(window=20).mean().iloc[-1]

            # 3. MACD (12, 26, 9)
            exp1 = hist['Close'].ewm(span=12, adjust=False).mean()
            exp2 = hist['Close'].ewm(span=26, adjust=False).mean()
            macd = exp1 - exp2
            signal_line = macd.ewm(span=9, adjust=False).mean()
            current_macd = macd.iloc[-1]
            current_signal = signal_line.iloc[-1]
            
            # 4. Bollinger Bands (20, 2)
            bb_sma = hist['Close'].rolling(window=20).mean()
            bb_std = hist['Close'].rolling(window=20).std()
            lower_band = bb_sma - (2 * bb_std)
            current_lower_band = lower_band.iloc[-1]

            # 5. Volume Average (20)
            avg_vol = hist['Volume'].rolling(window=20).mean().iloc[-1]

            # ---------------------------
            # SCORING LOGIC
            # ---------------------------
            score = 0
            reasons = []
            
            # RSI Logic (Momentum)
            if current_rsi < 30: 
                score += 2
                reasons.append("Oversold (RSI < 30)")
            elif current_rsi > 70:
                score -= 2
                reasons.append("Overbought (RSI > 70)")
            elif current_rsi > 50 and current_rsi < 70:
                score += 0.5 # Healthy uptrend territory

            # Trend Logic (MAs)
            if current_price > sma_20: 
                score += 1
                reasons.append("Price > SMA20 (Uptrend)")
            
            if sma_20 > sma_50: 
                score += 1
                reasons.append("Golden Cross (Bullish)")
                
            # MACD Logic (Momentum Direction)
            if current_macd > current_signal:
                score += 1
                reasons.append("MACD Bullish")
                
            # Volume Logic (Conviction)
            if volume > (avg_vol * 1.5):
                score += 1
                reasons.append("High Volume Spike")
                
            # Bollinger Band Logic (Mean Reversion)
            if current_price < current_lower_band:
                score += 2
                reasons.append("Price below Lower Band (Dip Buy)")
            
            # ---------------------------
            # DETERMINE FINAL SIGNAL
            # ---------------------------
            if score >= 4:
                signal = "STRONG BUY"
            elif score >= 2:
                signal = "BUY"
            elif score >= 0.5:
                signal = "WATCH"
            elif score < 0:
                signal = "SELL / AVOID"
            else:
                signal = "NEUTRAL"
            
            reason_str = ", ".join(reasons) if reasons else "No clear signal"

            data.append({
                "Ticker": ticker,
                "Price": round(current_price, 3),
                "Change %": round(((current_price - prev_close)/prev_close)*100, 2),
                "Volume": volume,
                "Signal": signal,
                "Why?": reason_str,
                "RSI": round(current_rsi, 2),
                "Trend (SMA50)": round(sma_50, 3)
            })
        except Exception:
            continue

    return pd.DataFrame(data)

def plot_chart(ticker):
    df = yf.download(ticker, period="6mo", auto_adjust=True)
    df['SMA20'] = df['Close'].rolling(window=20).mean()
    df['SMA50'] = df['Close'].rolling(window=50).mean()

    fig = go.Figure()
    fig.add_trace(go.Candlestick(x=df.index, open=df['Open'], high=df['High'], low=df['Low'], close=df['Close'], name='Price'))
    fig.add_trace(go.Scatter(x=df.index, y=df['SMA20'], line=dict(color='cyan', width=1), name='Short Term Trend (20d)'))
    fig.add_trace(go.Scatter(x=df.index, y=df['SMA50'], line=dict(color='orange', width=1), name='Long Term Trend (50d)'))
    
    fig.update_layout(
        title=f"Chart: {ticker}", 
        yaxis_title="Price ($)", 
        xaxis_rangeslider_visible=False, 
        template="plotly_dark", 
        height=400,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    return fig

# --- HELPER FUNCTIONS: SENTIMENT ---

def get_recommendation(score, count):
    if score >= 0.15:
        direction, color = "POSITIVE", "#00ff00" # Green
    elif score <= -0.15:
        direction, color = "NEGATIVE", "#ff4b4b" # Red
    else:
        direction, color = "NEUTRAL", "#cccccc" # Grey

    if count < 3:
        strength, desc = "Low", "Not enough news to be sure."
    elif count >= 8:
        strength, desc = "High", "Lots of news confirming this."
    else:
        strength, desc = "Medium", "Standard amount of news."

    label = f"{direction} ({strength} Confidence)"
    return label, color, desc

@st.cache_data(ttl=300)
def fetch_news_sentiment(topics):
    RSS_URL_TEMPLATE = "https://news.google.com/rss/search?q={topic}+when:1d&hl=en-US&gl=US&ceid=US:en"
    news_items = []

    for topic in topics:
        try:
            feed_url = RSS_URL_TEMPLATE.format(topic=topic)
            feed = feedparser.parse(feed_url)
            
            for entry in feed.entries[:15]:
                title = entry.title.rsplit(' - ', 1)[0]
                score = analyzer.polarity_scores(title)['compound']
                
                news_items.append({
                    'Topic': topic,
                    'Title': title,
                    'Source': entry.source.get('title', 'Unknown'),
                    'Score': score,
                    'Link': entry.link,
                    'Published': entry.published
                })
        except Exception:
            continue
            
    return pd.DataFrame(news_items)

# --- SIDEBAR: GLOBAL SETTINGS ---
st.sidebar.title("🎯 Easy Stock Hunter")

# Add a User Guide
with st.sidebar.expander("📘 Quick Guide (Read Me!)", expanded=False):
    st.markdown("""
    **What do the signals mean?**
    * **RSI (Momentum):** * Below 30 = Stock is "Cheap" (Oversold).
        * Above 70 = Stock is "Expensive" (Overbought).
    * **SMA (Trend):**
        * If price is above the line, the trend is UP.
    * **Sentiment:**
        * Checks Google News for positive/negative headlines.
    """)

with st.sidebar.expander("⚙️ Screener Filters", expanded=True):
    # Category Selection
    selected_sector = st.selectbox("Select Market Sector:", list(SECTOR_LISTS.keys()))
    
    # Get base list from selection
    base_tickers = SECTOR_LISTS[selected_sector]
    
    # Optional Manual Entry
    manual_tickers = st.text_area("Add Specific Stocks (Optional)", "", height=60, help="Want to check specific stocks? Add ticker symbols here (e.g., AAPL, TSLA).")
    
    # Combine lists
    extra_tickers = [x.strip().upper() for x in manual_tickers.split(',') if x.strip()]
    ticker_list = list(set(base_tickers + extra_tickers))
    
    st.markdown("---")
    max_price = st.slider("Max Stock Price ($)", 0.0, 20.0, 10.0, 0.5, help="Only show stocks cheaper than this price.")
    min_volume = st.number_input("Min Volume", value=500000, step=100000, help="Filter out stocks that don't trade enough shares.")

with st.sidebar.expander("🗣️ Hype Scanner Topics", expanded=False):
    default_topics = "Bitcoin, Ethereum, Solana, NVIDIA, Tesla, Gold"
    narrative_input = st.text_area("Keywords/Stocks", value=default_topics, height=100)
    topic_list = [x.strip() for x in narrative_input.split(',') if x.strip()]

st.sidebar.info("Disclaimer: This tool is for educational purposes only. Trading penny stocks is risky.")

# --- MAIN APP STRUCTURE ---
st.title("Simple Stock Screener & Hype Check")
st.caption("A friendly tool to find trading ideas and check news sentiment.")

tab1, tab2 = st.tabs(["📊 Stock Screener", "📰 Market Hype Scanner"])

# --- TAB 1: TECHNICAL SCREENER ---
with tab1:
    col1, col2 = st.columns([3, 1])
    with col1:
        st.markdown(f"#### Step 1: Scanning '{selected_sector}'")
    with col2:
        run_btn = st.button("🔎 Scan Stocks", type="primary", use_container_width=True)

    # --- SESSION STATE MANAGEMENT ---
    # This prevents the data from disappearing when you interact with the chart selector
    if run_btn:
        with st.spinner(f"Scanning {len(ticker_list)} stocks for patterns..."):
            raw_df = fetch_stock_data(ticker_list)
            st.session_state['screener_data'] = raw_df # Save to session state

    # Check if data exists in session state
    if 'screener_data' in st.session_state and not st.session_state['screener_data'].empty:
        df = st.session_state['screener_data']

        # Apply Filters (Real-time, no re-fetch needed)
        filtered_df = df[
            (df['Price'] <= max_price) & 
            (df['Volume'] >= min_volume)
        ].sort_values(by='Signal', ascending=False)

        if filtered_df.empty:
            st.warning("No stocks matched your price/volume filters. Try increasing the Max Price or lowering Volume.")
        else:
            if run_btn: # Only show success message on the specific run
                st.success(f"Found {len(filtered_df)} interesting stocks!")
            
            def color_signals(val):
                color = 'white'
                if val == 'STRONG BUY': color = '#00ff00'
                elif val == 'BUY': color = '#aaffaa'
                elif val == 'WATCH': color = '#ffff00'
                elif val == 'SELL / AVOID': color = '#ff5555'
                return f'color: {color}; font-weight: bold'

            # Clean up columns for display
            display_df = filtered_df[["Ticker", "Price", "Change %", "Signal", "Why?", "Volume"]]

            st.dataframe(
                filtered_df.style.map(color_signals, subset=['Signal'])
                .format({"Price": "${:.3f}", "Volume": "{:,}", "Change %": "{:+.2f}%"}),
                use_container_width=True,
                height=400,
                column_config={
                    "Why?": st.column_config.TextColumn("Reason for Signal", width="medium"),
                }
            )
            
            # --- DEEP DIVE SECTION ---
            st.markdown("---")
            st.markdown("#### Step 2: Check the Chart")
            
            selected_ticker = st.selectbox("Select a stock from the list above to see details:", filtered_df['Ticker'].tolist())
            
            if selected_ticker:
                row = filtered_df[filtered_df['Ticker'] == selected_ticker].iloc[0]
                
                # Metrics Row
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Current Price", f"${row['Price']}", f"{row['Change %']}%")
                m2.metric("Signal", row['Signal'])
                m3.metric("RSI (Momentum)", row['RSI'], help="Below 30 is oversold, Above 70 is overbought.")
                m4.metric("Volume", f"{row['Volume']:,}")
                
                # Chart & News
                c1, c2 = st.columns([2, 1])
                with c1:
                    st.plotly_chart(plot_chart(selected_ticker), use_container_width=True)
                
                with c2:
                    st.markdown(f"**Quick News Check: {selected_ticker}**")
                    if st.button(f"Analyze News for {selected_ticker}"):
                        with st.spinner("Reading headlines..."):
                            news_df = fetch_news_sentiment([selected_ticker])
                            if not news_df.empty:
                                avg = news_df['Score'].mean()
                                cnt = len(news_df)
                                rec, col, desc = get_recommendation(avg, cnt)
                                
                                st.markdown(f"""
                                <div style="background-color: #333; padding: 10px; border-radius: 5px; border-left: 5px solid {col}">
                                    <h3 style="margin:0; color: {col}">{rec}</h3>
                                    <p style="margin:0; font-size: 0.9em">{desc}</p>
                                </div>
                                """, unsafe_allow_html=True)
                                
                                with st.expander("View Headlines"):
                                    for _, n in news_df.head(3).iterrows():
                                        st.markdown(f"- [{n['Title']}]({n['Link']})")
                            else:
                                st.warning("No recent news found.")
                    else:
                        st.info("Click the button to see if the news is good or bad.")

    elif 'screener_data' not in st.session_state and not run_btn:
         st.info("👈 Click **Scan Stocks** to start finding opportunities.")
    elif 'screener_data' in st.session_state and st.session_state['screener_data'].empty:
        st.error("Could not fetch data. Please check your internet connection or the ticker symbols.")

# --- TAB 2: NARRATIVE SCANNER ---
with tab2:
    col1, col2 = st.columns([3, 1])
    with col1:
        st.markdown("#### AI News Analysis")
        st.caption("See if the news is positive or negative for major topics.")
    with col2:
        scan_btn = st.button("📡 Scan Narratives", type="primary", use_container_width=True)

    if scan_btn:
        with st.spinner(f"Reading news for {len(topic_list)} topics..."):
            df_news = fetch_news_sentiment(topic_list)

        if not df_news.empty:
            summary_data = []
            for topic in topic_list:
                topic_df = df_news[df_news['Topic'] == topic]
                if not topic_df.empty:
                    avg_score = topic_df['Score'].mean()
                    count = len(topic_df)
                    signal, color, desc = get_recommendation(avg_score, count)
                    summary_data.append({
                        "Asset": topic,
                        "Sentiment": avg_score,
                        "Volume": count,
                        "Signal": signal,
                        "Color": color,
                        "Desc": desc
                    })
            
            signal_df = pd.DataFrame(summary_data).sort_values(by='Sentiment', ascending=False)

            # Display Signals in Grid
            cols = st.columns(3)
            for index, row in signal_df.iterrows():
                col = cols[index % 3]
                with col:
                    st.markdown(f"""
                    <div class="sentiment-card" style="border-left: 5px solid {row['Color']};">
                        <h3 style="margin:0;">{row['Asset']}</h3>
                        <h4 style="color: {row['Color']}; margin: 5px 0;">{row['Signal']}</h4>
                        <p style="font-size: 0.9em; color: #aaa;">
                            <b>Score:</b> {row['Sentiment']:.2f} | <b>Articles:</b> {row['Volume']}
                        </p>
                        <p style="font-size: 0.8em; font-style: italic; color: #ccc;">{row['Desc']}</p>
                    </div>
                    """, unsafe_allow_html=True)
            
            # --- News Detail ---
            st.markdown("---")
            st.subheader("📰 Headlines from Top Result")
            if not signal_df.empty:
                top_asset = signal_df.iloc[0]['Asset']
                st.markdown(f"**{top_asset}** seems to be the most positive right now.")
                
                with st.expander(f"Show {top_asset} Headlines"):
                    top_news = df_news[df_news['Topic'] == top_asset].head(5)
                    for _, row in top_news.iterrows():
                        st.markdown(f"**{row['Source']}**: [{row['Title']}]({row['Link']})")
        else:
            st.warning("No news found for these topics.")