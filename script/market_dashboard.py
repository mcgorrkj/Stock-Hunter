import streamlit as st
import feedparser
import pandas as pd
import nltk
import plotly.express as px
from nltk.sentiment.vader import SentimentIntensityAnalyzer
from datetime import datetime

# --- APP CONFIGURATION ---
st.set_page_config(
    page_title="Market Narrative Scanner",
    page_icon="⚡",
    layout="wide"
)

# --- SETUP: NLTK ---
@st.cache_resource
def setup_nltk():
    try:
        nltk.data.find('sentiment/vader_lexicon.zip')
    except LookupError:
        nltk.download('vader_lexicon', quiet=True)
    return SentimentIntensityAnalyzer()

analyzer = setup_nltk()

# --- BACKEND LOGIC ---
def get_recommendation(score, count):
    """
    Generates a trading signal based on sentiment score and article volume.
    Returns: (Signal Label, Color, Description)
    """
    # 1. Determine Direction
    if score >= 0.15:
        direction = "BULLISH"
        color = "green"
    elif score <= -0.15:
        direction = "BEARISH"
        color = "red"
    else:
        direction = "NEUTRAL"
        color = "gray"

    # 2. Determine Strength/Confidence based on volume
    if count < 3:
        strength = "Weak/Speculative"
        desc = "Not enough data to be confident."
    elif count >= 8:
        strength = "Strong"
        desc = "High conviction based on strong news volume."
    else:
        strength = "Moderate"
        desc = "Standard news volume."

    # 3. Create Final Label
    if direction == "NEUTRAL":
        label = "HOLD ✋"
    elif direction == "BULLISH":
        label = f"{strength.upper()} BUY 🚀" if strength != "Weak/Speculative" else "SPECULATIVE BUY 🎲"
    else:
        label = f"{strength.upper()} SELL 🔻" if strength != "Weak/Speculative" else "SPECULATIVE SELL 🎲"

    return label, color, desc

@st.cache_data(ttl=300)
def fetch_news_sentiment(topics):
    RSS_URL_TEMPLATE = "https://news.google.com/rss/search?q={topic}+when:1d&hl=en-US&gl=US&ceid=US:en"
    news_items = []

    for topic in topics:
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
            
    return pd.DataFrame(news_items)

# --- FRONTEND: SIDEBAR ---
with st.sidebar:
    st.header("⚙️ Configuration")
    default_topics = "Bitcoin, Ethereum, Solana, NVIDIA, Tesla, Gold"
    user_input = st.text_area("Assets to Scan", value=default_topics, height=100)
    topic_list = [x.strip() for x in user_input.split(',') if x.strip()]
    
    st.markdown("---")
    st.caption("⚠️ **Disclaimer:** This tool analyzes language patterns in news headlines. It does not provide financial advice. Trading assets involves risk.")
    
    if st.button("🚀 Scan Market", type="primary", use_container_width=True):
        st.session_state['scan_trigger'] = True

# --- FRONTEND: MAIN AREA ---
st.title("⚡ Market Narrative Scanner")
st.markdown("### AI-Powered Sentiment & Trading Signals")

if 'scan_trigger' in st.session_state and st.session_state['scan_trigger']:
    with st.spinner(f"Analyzing narratives for {len(topic_list)} assets..."):
        df = fetch_news_sentiment(topic_list)

    if not df.empty:
        # Create a summary dataframe for the signals
        summary_data = []
        for topic in topic_list:
            topic_df = df[df['Topic'] == topic]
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

        # --- SECTION 1: TRADING SIGNALS (THE NEW PART) ---
        st.subheader("🎯 Active Trading Signals")
        
        # Display signals in a responsive grid
        cols = st.columns(3)
        for index, row in signal_df.iterrows():
            # Cycle through columns (0, 1, 2, 0, 1, 2...)
            col = cols[index % 3]
            
            with col:
                # Custom HTML card for the signal
                st.markdown(f"""
                <div style="
                    border: 1px solid #ddd; 
                    border-radius: 10px; 
                    padding: 15px; 
                    margin-bottom: 20px;
                    border-left: 5px solid {row['Color']};
                ">
                    <h3 style="margin:0;">{row['Asset']}</h3>
                    <h4 style="color: {row['Color']}; margin: 5px 0;">{row['Signal']}</h4>
                    <p style="font-size: 0.9em; color: #666;">
                        <b>Score:</b> {row['Sentiment']:.2f} | <b>Articles:</b> {row['Volume']}
                    </p>
                    <p style="font-size: 0.8em; font-style: italic;">{row['Desc']}</p>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("---")

        # --- SECTION 2: VISUALS ---
        col_chart, col_raw = st.columns([2, 1])
        
        with col_chart:
            st.subheader("📊 Sentiment Strength")
            fig = px.bar(
                signal_df, 
                x='Sentiment', 
                y='Asset', 
                orientation='h',
                color='Sentiment',
                color_continuous_scale=['red', 'gray', 'green'],
                range_color=[-0.5, 0.5],
                text_auto='.2f'
            )
            st.plotly_chart(fig, use_container_width=True)

        with col_raw:
            st.subheader("📰 Latest Headlines")
            # Show top 5 headlines for the highest sentiment asset
            top_asset = signal_df.iloc[0]['Asset']
            st.caption(f"Showing news for **{top_asset}**")
            
            top_news = df[df['Topic'] == top_asset].head(5)
            for _, row in top_news.iterrows():
                st.markdown(f"**[{row['Source']}]** [{row['Title']}]({row['Link']})")
                st.divider()

    else:
        st.warning("No news found. Please check your internet or topic list.")

else:
    st.info("👈 Enter your assets in the sidebar and hit **Scan Market** to generate signals.")