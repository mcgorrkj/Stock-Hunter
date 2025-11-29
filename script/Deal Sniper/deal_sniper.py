import streamlit as st
import requests
from bs4 import BeautifulSoup
import pandas as pd
import re
import urllib.parse

# --- CONFIGURATION ---
st.set_page_config(page_title="eBay Sniper Pro", page_icon="🎯", layout="wide")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

def clean_price(price_str):
    """Converts '$1,200.00' to float 1200.00"""
    try:
        clean = re.sub(r'[^\d.]', '', price_str.split(' to ')[0])
        return float(clean)
    except:
        return 0.0

def parse_search_term(url):
    """Extracts the search keyword (_nkw) from an eBay URL."""
    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)
    return params.get('_nkw', [None])[0]

def get_sold_data(keyword):
    """Scrapes 'Sold' listings to find true market value."""
    # Construct the "Sold & Completed" URL
    base_url = "https://www.ebay.com/sch/i.html"
    params = {
        "_nkw": keyword,
        "LH_Sold": "1",
        "LH_Complete": "1",
        "LH_PrefLoc": "1", # Preferred location (usually US)
    }
    sold_url = f"{base_url}?{urllib.parse.urlencode(params)}"
    
    try:
        response = requests.get(sold_url, headers=HEADERS)
        soup = BeautifulSoup(response.text, 'html.parser')
        prices = []
        
        listings = soup.find_all('li', class_='s-item')
        for listing in listings:
            # Skip "Shop on eBay" header
            if "Shop on eBay" in listing.text: continue
                
            price_el = listing.find('span', class_='s-item__price')
            if price_el:
                prices.append(clean_price(price_el.text))
                
        # Return metrics
        if prices:
            avg_price = sum(prices) / len(prices)
            return avg_price, len(prices)
        return 0, 0
        
    except Exception as e:
        print(f"Error scraping sold: {e}")
        return 0, 0

def scrape_ebay(search_url):
    """Scrapes Active listings for deals and hotness."""
    try:
        response = requests.get(search_url, headers=HEADERS)
        soup = BeautifulSoup(response.text, 'html.parser')
        
        items = []
        listings = soup.find_all('li', class_='s-item')
        
        for listing in listings:
            try:
                title_el = listing.find('div', class_='s-item__title')
                price_el = listing.find('span', class_='s-item__price')
                link_el = listing.find('a', class_='s-item__link')
                
                if title_el and price_el and link_el:
                    title = title_el.text
                    if title == "Shop on eBay": continue
                        
                    price_str = price_el.text
                    price = clean_price(price_str)
                    link = link_el['href']
                    
                    # --- NEW: DETECT HOTNESS ---
                    # eBay puts "25 watchers" or "10 sold" in specific spans
                    hotness_text = ""
                    hot_el = listing.find('span', class_='s-item__hotness')
                    if not hot_el:
                        hot_el = listing.find('span', class_='s-item__dynamic')
                    
                    if hot_el:
                        hotness_text = hot_el.text.replace("watching", "Watchers")

                    # Image
                    img_el = listing.find('img')
                    img_url = img_el['src'] if img_el else None

                    items.append({
                        "Title": title,
                        "Price": price,
                        "Display Price": price_str,
                        "Link": link,
                        "Image": img_url,
                        "Hotness": hotness_text
                    })
            except Exception:
                continue
                
        return pd.DataFrame(items)
    except Exception as e:
        st.error(f"Error scraping eBay: {e}")
        return pd.DataFrame()

# --- FRONTEND ---
with st.sidebar:
    st.header("🎯 Sniper Config")
    url_input = st.text_input("Paste eBay Search URL", placeholder="https://www.ebay.com/sch/...")
    
    st.markdown("### 💰 Profit Settings")
    # Instead of a max price, we now ask for your target profit margin
    target_discount = st.slider("Min Discount vs Market Value (%)", 10, 80, 30)
    
    check_market = st.checkbox("Analyze 'Sold' Data (Slower but Smarter)", value=True)
    
    st.markdown("---")
    run_btn = st.button("🔎 Scan for Deals", type="primary")

st.title("🎯 eBay Deal Sniper Pro")

if run_btn and url_input:
    # 1. Scrape Active Listings
    with st.spinner("Scanning active listings..."):
        df = scrape_ebay(url_input)
    
    if not df.empty:
        # 2. Analyze Market (If checked)
        market_price = 0
        sold_volume = 0
        
        if check_market:
            keyword = parse_search_term(url_input)
            if keyword:
                with st.spinner(f"Checking sold history for '{keyword}'..."):
                    market_price, sold_volume = get_sold_data(keyword)
            else:
                st.warning("Could not detect search term for market analysis. Using active average.")
                market_price = df['Price'].mean()
        else:
            market_price = df['Price'].mean()

        # 3. Filter for Deals
        # We only want items significantly cheaper than the market price
        df['Discount'] = ((market_price - df['Price']) / market_price) * 100
        deals = df[df['Discount'] >= target_discount].copy()
        deals = deals.sort_values(by='Price', ascending=True)
        
        # METRICS ROW
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Deals Found", len(deals))
        m2.metric("True Market Value", f"${market_price:.2f}")
        if check_market:
            m3.metric("Sales Velocity", f"{sold_volume}+ Sold", delta="Recent History")
        else:
            m3.metric("Items Scanned", len(df))
            
        # 4. Display Results
        st.markdown("### 🔥 High-Margin Flips")
        
        if len(deals) > 0:
            for index, row in deals.iterrows():
                with st.container():
                    c1, c2 = st.columns([1, 4])
                    with c1:
                        if row['Image']: st.image(row['Image'], width=150)
                    with c2:
                        # Add Fire Icon if it has watchers or sold count
                        hot_tag = f"🔥 {row['Hotness']}" if row['Hotness'] else ""
                        
                        st.subheader(f"{row['Title']}")
                        st.markdown(f"**Buy:** :green[{row['Display Price']}] | **Sell:** ${market_price:.0f}")
                        
                        # Tags
                        tags = f"**{row['Discount']:.0f}% OFF**"
                        if hot_tag: tags += f" • :orange[{hot_tag}]"
                        st.markdown(tags)
                        
                        st.link_button("👉 Snatch It", row['Link'])
                    st.divider()
        else:
            st.info(f"No deals found with {target_discount}% discount. The market price is ${market_price:.2f}. Try lowering your discount target.")
            
    else:
        st.error("No listings found. Check the URL.")