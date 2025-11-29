import streamlit as st
import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
from urllib.parse import urlparse

# --- SEARCH LIBRARY SETUP ---
# We prefer DuckDuckGo because Google blocks bots aggressively.
try:
    from duckduckgo_search import DDGS
    SEARCH_PROVIDER = "ddg"
except ImportError:
    try:
        from googlesearch import search
        SEARCH_PROVIDER = "google"
    except ImportError:
        SEARCH_PROVIDER = None

# --- CONFIGURATION ---
st.set_page_config(page_title="Local SEO Auditor", page_icon="🕵️‍♂️", layout="wide")

def analyze_seo(url):
    results = {"score": 100, "issues": [], "passed": [], "estimated_cost": 0}
    
    # Ensure URL schema
    if not url.startswith('http'):
        url = f"https://{url}"

    # 1. Server & Speed Check
    try:
        start_time = time.time()
        # Fake a real browser to avoid being blocked
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
        }
        response = requests.get(url, timeout=15, headers=headers)
        load_time = time.time() - start_time
        
        if response.status_code != 200:
            results["score"] -= 100
            results["issues"].append(f"❌ Website is down or blocking bots (Status: {response.status_code})")
            return results 
        
        if load_time < 0.8:
            results["passed"].append(f"✅ Fast Server Response ({load_time:.2f}s)")
        elif load_time < 2.5:
            results["passed"].append(f"⚠️ Server Response could be faster ({load_time:.2f}s)")
            results["score"] -= 5
            results["estimated_cost"] += 50
        else:
            results["issues"].append(f"❌ Slow Server Response ({load_time:.2f}s) - Google hates this!")
            results["score"] -= 15
            results["estimated_cost"] += 150 

    except Exception as e:
        return {
            "score": 0, 
            "issues": [f"❌ Critical Error: Could not connect ({e})"], 
            "passed": [], 
            "estimated_cost": 0
        }

    # 2. Parse HTML
    soup = BeautifulSoup(response.text, 'html.parser')
    
    # 3. Meta Title Check
    title = soup.find('title')
    if title:
        t_text = title.get_text().strip()
        if len(t_text) < 10:
            results["issues"].append("❌ Title tag is too short (hard to rank).")
            results["score"] -= 10
            results["estimated_cost"] += 50
        elif len(t_text) > 70:
            results["issues"].append("⚠️ Title tag is too long (will get cut off in Google).")
            results["score"] -= 5
            results["estimated_cost"] += 25
        else:
            results["passed"].append(f"✅ Title Tag is perfect length ({len(t_text)} chars).")
    else:
        results["issues"].append("❌ Missing Title Tag (Critical SEO failure).")
        results["score"] -= 20
        results["estimated_cost"] += 75

    # 4. Meta Description Check
    desc = soup.find('meta', attrs={'name': 'description'})
    if not desc:
        # Try case-insensitive search
        desc = soup.find('meta', attrs={'name': lambda x: x and x.lower() == 'description'})

    if desc and desc.get('content'):
        d_len = len(desc['content'])
        if d_len < 50:
            results["issues"].append("⚠️ Meta Description is too short.")
            results["score"] -= 5
            results["estimated_cost"] += 25
        else:
            results["passed"].append("✅ Meta Description exists.")
    else:
        results["issues"].append("❌ Missing Meta Description (Lower click-through rate).")
        results["score"] -= 15
        results["estimated_cost"] += 50

    # 5. H1 Tag Check (Header)
    h1s = soup.find_all('h1')
    if len(h1s) == 0:
        results["issues"].append("❌ Missing <h1> tag. Google doesn't know main topic.")
        results["score"] -= 15
        results["estimated_cost"] += 50
    elif len(h1s) > 1:
        results["issues"].append("⚠️ Multiple <h1> tags found (Confusing for bots).")
        results["score"] -= 5
        results["estimated_cost"] += 25
    else:
        results["passed"].append(f"✅ Single <h1> tag found: '{h1s[0].get_text().strip()[:30]}...'")

    # 6. Image Alt Text Check
    images = soup.find_all('img')
    missing_alt = 0
    for img in images:
        if not img.get('alt'):
            missing_alt += 1
    
    if missing_alt > 0:
        penalty = min(20, missing_alt * 2) 
        results["issues"].append(f"❌ {missing_alt} images missing 'Alt Text' (Bad for accessibility & SEO).")
        results["score"] -= penalty
        results["estimated_cost"] += min(200, missing_alt * 10) 
    else:
        results["passed"].append(f"✅ All {len(images)} images have Alt Text.")

    return results

def generate_email(url, issues, score, cost):
    issues_list = "\n".join([f"- {i}" for i in issues[:3]])
    return f"""Subject: I found a few issues on {url}

Hi there,

I was visiting your website today and noticed a few technical issues that might be hurting your ranking on Google:

{issues_list}

I ran a quick audit and your site scored a {score}/100. 

Based on the errors found, a typical agency might charge around ${cost} to fix these. 
However, I specialize in helping local businesses and could get this sorted for you much more affordably this week.

Would you be open to a quick chat?

Best,
[Your Name]"""

def run_audit_batch(df):
    results_list = []
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    total_urls = len(df)
    
    for i, row in df.iterrows():
        url = row['URL']
        status_text.text(f"Auditing ({i+1}/{total_urls}): {url}")
        
        audit_data = analyze_seo(url)
        
        results_list.append({
            "URL": url,
            "Score": audit_data['score'],
            "Est. Fix Cost ($)": audit_data['estimated_cost'],
            "Critical Issues": len(audit_data['issues']),
            "Top Issue": audit_data['issues'][0] if audit_data['issues'] else "None",
            "Email Draft": generate_email(url, audit_data['issues'], audit_data['score'], audit_data['estimated_cost'])
        })
        
        progress_bar.progress((i + 1) / total_urls)
        time.sleep(0.5) 
    
    st.success("✅ Audit Complete!")
    results_df = pd.DataFrame(results_list)
    
    leads = results_df[results_df['Score'] < 60]
    st.subheader(f"🔥 Hot Leads Found: {len(leads)}")
    st.dataframe(leads)
    
    csv = results_df.to_csv(index=False).encode('utf-8')
    st.download_button(
        label="Download Full Audit Report (CSV)",
        data=csv,
        file_name='seo_audit_results.csv',
        mime='text/csv',
    )

# --- FRONTEND ---
st.title("🕵️‍♂️ SEO Auditor Pro")

with st.sidebar:
    st.header("Mode Selection")
    mode = st.radio("Choose Mode:", ["Single URL", "Bulk CSV Upload", "Auto-Find Leads"])
    
    st.markdown("---")
    
    target_df = None
    start_audit = False

    if mode == "Single URL":
        url_input = st.text_input("Enter Client URL", placeholder="https://example.com")
        if st.button("Generate Audit Report", type="primary"):
            if url_input:
                target_df = pd.DataFrame({"URL": [url_input]})
                start_audit = True
            else:
                st.warning("Please enter a URL")

    elif mode == "Bulk CSV Upload":
        st.info("Upload a CSV with a column named 'URL'")
        uploaded_file = st.file_uploader("Upload CSV", type=["csv"])
        if uploaded_file:
            df = pd.read_csv(uploaded_file)
            if "URL" in df.columns:
                target_df = df
                if st.button("Start Bulk Audit", type="primary"):
                    start_audit = True
            else:
                st.error("CSV must have a 'URL' column")

    elif mode == "Auto-Find Leads":
        if not SEARCH_PROVIDER:
            st.error("⚠️ No search library found! Please run: `pip install duckduckgo-search`")
        else:
            st.info(f"Using **{SEARCH_PROVIDER.upper()}** to find leads.")
            niche = st.text_input("Business Type", value="Plumbers")
            city = st.text_input("City", value="Austin, TX")
            num_results = st.slider("Max Results to Scan", 5, 30, 10)
            
            if st.button("🔍 Find & Audit Leads", type="primary"):
                with st.spinner(f"Searching for {niche} in {city}..."):
                    query = f"{niche} in {city}"
                    found_urls = []
                    excluded = ['yelp', 'facebook', 'instagram', 'linkedin', 'thumbtack', 
                                'angi', 'tripadvisor', 'yellowpages', 'bbb', 'mapquest', 'pinterest']
                    
                    try:
                        search_results = []
                        if SEARCH_PROVIDER == "ddg":
                            # DuckDuckGo Search
                            with DDGS() as ddgs:
                                gen = ddgs.text(query, max_results=num_results*3)
                                for r in gen:
                                    search_results.append(r['href'])
                        
                        elif SEARCH_PROVIDER == "google":
                            # Google Search Fallback
                            from googlesearch import search
                            # Handle different library versions
                            try:
                                gen = search(query, num_results=num_results*3, advanced=True)
                                for r in gen:
                                    search_results.append(r.url)
                            except TypeError:
                                # Fallback for older googlesearch libraries
                                gen = search(query, stop=num_results*3)
                                for r in gen:
                                    search_results.append(str(r))

                        # Filter Results
                        for link in search_results:
                            domain = urlparse(link).netloc
                            if not any(ex in domain for ex in excluded):
                                found_urls.append(link)
                            if len(found_urls) >= num_results:
                                break
                        
                        if found_urls:
                            st.success(f"Found {len(found_urls)} potential business sites!")
                            target_df = pd.DataFrame({"URL": found_urls})
                            start_audit = True
                        else:
                            st.warning("No business websites found. Try a different city or niche.")
                            
                    except Exception as e:
                        st.error(f"Search failed: {e}")

# --- MAIN EXECUTION LOGIC ---
if start_audit and target_df is not None:
    if len(target_df) == 1:
        # Single URL Logic
        url = target_df.iloc[0]['URL']
        with st.spinner(f"Auditing {url}..."):
            data = analyze_seo(url)
            
        score = data['score']
        cost = data['estimated_cost']
        
        if score >= 80:
            score_color = "green"
            msg = "Excellent Health 🟢"
        elif score >= 50:
            score_color = "orange"
            msg = "Needs Improvement 🟠"
        else:
            score_color = "red"
            msg = "Critical Condition 🔴"

        c1, c2 = st.columns([1, 3])
        with c1:
            st.markdown(f"<h1 style='text-align: center; color: {score_color}; font-size: 80px;'>{score}</h1>", unsafe_allow_html=True)
            st.markdown(f"<h3 style='text-align: center;'>{msg}</h3>", unsafe_allow_html=True)
        
        with c2:
            st.subheader("Audit Summary")
            st.write(f"**Target URL:** {url}")
            st.write(f"**Issues Found:** {len(data['issues'])}")
            st.write(f"**Estimated Fix Value:** :green[**${cost}**]")
            st.progress(score / 100)

        st.divider()
        c3, c4 = st.columns(2)
        with c3:
            st.subheader("🚨 Critical Issues")
            if data['issues']:
                for issue in data['issues']:
                    st.error(issue)
            else:
                st.success("No critical issues found!")
        with c4:
            st.subheader("✅ Passed Tests")
            for item in data['passed']:
                st.success(item)

        st.divider()
        st.subheader("📧 Quick Pitch Email")
        st.code(generate_email(url, data['issues'], score, cost), language=None)

    else:
        # Batch Logic
        run_audit_batch(target_df)

elif not start_audit:
    st.info("👈 Select a mode in the sidebar to begin.")