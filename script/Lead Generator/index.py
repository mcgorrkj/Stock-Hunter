import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog
import threading
import csv
import re
import requests
import dns.resolver
import random
import time
import concurrent.futures
from urllib.parse import urljoin, quote_plus
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager

# --- CONFIGURATION ---
DEFAULT_USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.1.1 Safari/605.1.15',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:89.0) Gecko/20100101 Firefox/89.0',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/92.0.4515.107 Safari/537.36'
]

# High-value niches for the dropdown
COMMON_SEARCHES = [
    "Solar Installers",
    "Roofing Contractors",
    "Real Estate Agents",
    "HVAC Services",
    "Plumbers",
    "Electricians",
    "Dentists",
    "Chiropractors",
    "Digital Marketing Agencies",
    "Personal Injury Lawyers",
    "Interior Designers",
    "Landscapers"
]

# --- SITE DEFINITIONS ---
SITE_CONFIGS = {
    "YellowPages.com": {
        "url_pattern": "https://www.yellowpages.com/search?search_terms={term}&geo_location_terms={loc}",
        "selectors": {
            "card": ".result",
            "name": ".business-name",
            "phone": ".phones",
            "website": ".track-visit-website",
            "address": ".adr"
        }
    },
    "BBB.org (Better Business Bureau)": {
        "url_pattern": "https://www.bbb.org/search?find_country=USA&find_text={term}&near={loc}",
        "selectors": {
            "card": ".result-item",
            "name": "h3.result-item__name",
            "phone": ".result-item__phone",
            "website": "a.dtm-url",
            "address": ".result-item__address"
        }
    }
}

# --- GLOBAL STATE ---
STOP_FLAG = False

# --- LOGIC FUNCTIONS ---

def validate_email_mx(email):
    """Checks if the domain has valid MX records."""
    domain = email.split('@')[-1]
    try:
        records = dns.resolver.resolve(domain, 'MX')
        return True
    except:
        return False

def extract_site_details(url, log_callback):
    """Visits the website to extract emails, socials, and title."""
    data = {
        "emails": set(),
        "socials": {"Facebook": "", "Twitter": "", "Instagram": "", "LinkedIn": ""},
        "title": ""
    }
    
    headers = {'User-Agent': random.choice(DEFAULT_USER_AGENTS)}
    
    try:
        response = requests.get(url, headers=headers, timeout=15)
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # 1. Page Title
        if soup.title:
            data["title"] = soup.title.string.strip()[:100]

        # 2. Social Media
        for link in soup.find_all('a', href=True):
            href = link['href'].lower()
            if "facebook.com" in href: data["socials"]["Facebook"] = link['href']
            elif "twitter.com" in href or "x.com" in href: data["socials"]["Twitter"] = link['href']
            elif "instagram.com" in href: data["socials"]["Instagram"] = link['href']
            elif "linkedin.com" in href: data["socials"]["LinkedIn"] = link['href']

        # 3. Emails
        email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        data["emails"].update(re.findall(email_pattern, soup.get_text()))

        # 4. Contact Page Hunt
        contact_link = soup.find('a', href=re.compile(r'contact', re.IGNORECASE))
        if contact_link:
            try:
                contact_url = urljoin(url, contact_link.get('href'))
                resp_contact = requests.get(contact_url, headers=headers, timeout=10)
                data["emails"].update(re.findall(email_pattern, resp_contact.text))
            except:
                pass

    except Exception as e:
        pass 
    
    return data

def process_single_lead(lead_data, log_callback):
    """Worker function to process a single lead in a thread."""
    if STOP_FLAG: return lead_data

    website = lead_data.get("Website")
    valid_email = "N/A"
    
    if website:
        log_callback(f"Enriching: {lead_data['Company']}...", "INFO")
        site_data = extract_site_details(website, log_callback)
        
        # Validate Emails
        for email in site_data["emails"]:
            if any(x in email for x in ['.png', '.jpg', 'sentry', 'example', 'wix']): continue
            if validate_email_mx(email):
                valid_email = email
                log_callback(f"   >>> VERIFIED: {email}", "VALID")
                break
        
        lead_data["Email"] = valid_email
        lead_data["Title"] = site_data["title"]
        lead_data.update(site_data["socials"])
    else:
        lead_data["Email"] = "N/A"
        lead_data["Title"] = "N/A"
        lead_data["Facebook"] = ""
        lead_data["Twitter"] = ""
        lead_data["Instagram"] = ""
        lead_data["LinkedIn"] = ""
    
    return lead_data

# --- GUI CLASS ---

class LeadHarvesterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Lead Harvester Ultimate 7.0")
        self.root.geometry("850x700")
        
        style = ttk.Style()
        style.configure("TButton", font=("Helvetica", 10, "bold"), padding=8)
        style.configure("TLabel", font=("Helvetica", 10))

        # --- TABS ---
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill='both', expand=True, padx=10, pady=10)

        # Tab 1: Dashboard
        self.tab_dashboard = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_dashboard, text="  Dashboard  ")
        self.setup_dashboard(self.tab_dashboard)

        # Tab 2: Settings (Delays)
        self.tab_settings = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_settings, text="  Settings  ")
        self.setup_settings(self.tab_settings)

        # Status Bar
        self.status_var = tk.StringVar()
        self.status_var.set("Ready")
        self.status_bar = ttk.Label(root, textvariable=self.status_var, relief="sunken", anchor="w")
        self.status_bar.pack(side="bottom", fill="x")

    def setup_dashboard(self, parent):
        # Input Frame
        input_frame = ttk.LabelFrame(parent, text="Search Criteria", padding=(15, 10))
        input_frame.pack(fill="x", padx=10, pady=10)

        # Row 1
        ttk.Label(input_frame, text="Source:").grid(row=0, column=0, sticky="w", pady=5)
        self.source_combo = ttk.Combobox(input_frame, values=list(SITE_CONFIGS.keys()), width=20, state="readonly")
        self.source_combo.current(0)
        self.source_combo.grid(row=0, column=1, padx=5, pady=5)

        ttk.Label(input_frame, text="Keyword:").grid(row=0, column=2, sticky="w", pady=5)
        
        # Use Combobox for keyword to allow typing OR selecting common searches
        self.keyword_entry = ttk.Combobox(input_frame, values=COMMON_SEARCHES, width=23)
        self.keyword_entry.set("Solar Installers") # Default
        self.keyword_entry.grid(row=0, column=3, padx=5, pady=5)

        # Row 2
        ttk.Label(input_frame, text="Location:").grid(row=1, column=0, sticky="w", pady=5)
        self.location_entry = ttk.Entry(input_frame, width=20)
        self.location_entry.insert(0, "Miami, FL")
        self.location_entry.grid(row=1, column=1, padx=5, pady=5)

        ttk.Label(input_frame, text="Limit:").grid(row=1, column=2, sticky="w", pady=5)
        self.max_results = ttk.Entry(input_frame, width=10)
        self.max_results.insert(0, "20")
        self.max_results.grid(row=1, column=3, padx=5, sticky="w", pady=5)

        # Options
        opts_frame = ttk.Frame(input_frame)
        opts_frame.grid(row=2, column=0, columnspan=4, pady=10)
        
        self.headless_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts_frame, text="Headless (Invisible Browser)", variable=self.headless_var).pack(side="left", padx=10)
        
        self.strict_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts_frame, text="Strict Mode (Remove Empty Leads)", variable=self.strict_var).pack(side="left", padx=10)

        # Buttons
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(pady=5)
        self.start_btn = ttk.Button(btn_frame, text="▶ START SCRAPING", command=self.start_thread)
        self.start_btn.pack(side="left", padx=5)
        
        self.stop_btn = ttk.Button(btn_frame, text="⏹ STOP", command=self.stop_scraping, state="disabled")
        self.stop_btn.pack(side="left", padx=5)

        # Logs
        log_frame = ttk.LabelFrame(parent, text="Live Activity Log", padding=(10, 10))
        log_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        self.log_area = scrolledtext.ScrolledText(log_frame, height=15, state='disabled', font=("Consolas", 9))
        self.log_area.pack(fill="both", expand=True)
        
        self.log_area.tag_config("INFO", foreground="black")
        self.log_area.tag_config("SUCCESS", foreground="green")
        self.log_area.tag_config("ERROR", foreground="red")
        self.log_area.tag_config("VALID", foreground="blue", font=("Consolas", 9, "bold"))
        self.log_area.tag_config("PHASE", foreground="purple", font=("Consolas", 9, "bold"))

    def setup_settings(self, parent):
        # Delays
        delay_frame = ttk.LabelFrame(parent, text="Human Behavior (Anti-Ban)", padding=15)
        delay_frame.pack(fill="x", padx=10, pady=10)
        
        ttk.Label(delay_frame, text="Wait between requests (seconds):").pack(anchor="w")
        
        slider_frame = ttk.Frame(delay_frame)
        slider_frame.pack(fill="x", pady=5)
        
        ttk.Label(slider_frame, text="Min:").pack(side="left")
        self.min_delay = ttk.Entry(slider_frame, width=5)
        self.min_delay.insert(0, "1")
        self.min_delay.pack(side="left", padx=5)
        
        ttk.Label(slider_frame, text="Max:").pack(side="left")
        self.max_delay = ttk.Entry(slider_frame, width=5)
        self.max_delay.insert(0, "3")
        self.max_delay.pack(side="left", padx=5)

    def log(self, message, tag="INFO"):
        self.root.after(0, self._append_log, message, tag)

    def _append_log(self, message, tag):
        self.log_area.config(state='normal')
        self.log_area.insert(tk.END, message + "\n", tag)
        self.log_area.see(tk.END)
        self.log_area.config(state='disabled')

    def stop_scraping(self):
        global STOP_FLAG
        STOP_FLAG = True
        self.log("Stopping... (finishing current tasks)", "ERROR")
        self.stop_btn.config(state="disabled")

    def start_thread(self):
        global STOP_FLAG
        STOP_FLAG = False
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status_var.set("Running...")
        self.log_area.config(state='normal')
        self.log_area.delete(1.0, tk.END)
        self.log_area.config(state='disabled')
        
        t = threading.Thread(target=self.run_scraper)
        t.daemon = True
        t.start()

    def run_scraper(self):
        source_name = self.source_combo.get()
        term = self.keyword_entry.get()
        loc = self.location_entry.get()
        limit = int(self.max_results.get())
        is_headless = self.headless_var.get()
        is_strict = self.strict_var.get()
        
        # Get Settings
        min_wait = float(self.min_delay.get())
        max_wait = float(self.max_delay.get())
        
        config = SITE_CONFIGS[source_name]
        query = quote_plus(term)
        geo = quote_plus(loc)
        target_url = config["url_pattern"].format(term=query, loc=geo)
        
        self.log(f"Phase 1: Gathering Listings from {source_name}...", "PHASE")

        chrome_options = Options()
        if is_headless: chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled") 
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)

        driver = None
        raw_leads = []
        seen_companies = set()

        try:
            driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
            driver.get(target_url)

            if not is_headless:
                self.root.after(0, lambda: messagebox.showinfo("Action Required", "Please solve any CAPTCHAs then click OK."))
            else:
                self.log("Running headless. Waiting 5s...", "INFO")
                time.sleep(5)

            selectors = config["selectors"]
            cards = driver.find_elements(By.CSS_SELECTOR, selectors["card"])
            self.log(f"Found {len(cards)} listings. Limiting to {limit}.", "INFO")
            
            for i, card in enumerate(cards):
                if len(raw_leads) >= limit or STOP_FLAG: break
                
                try:
                    name = card.find_element(By.CSS_SELECTOR, selectors["name"]).text
                    if name in seen_companies: continue
                    seen_companies.add(name)

                    try: phone = card.find_element(By.CSS_SELECTOR, selectors["phone"]).text
                    except: phone = "N/A"
                    
                    try: 
                        website_elem = card.find_element(By.CSS_SELECTOR, selectors["website"])
                        website_url = website_elem.get_attribute("href")
                    except: website_url = None

                    address = "N/A"
                    if "address" in selectors:
                        try: address = card.find_element(By.CSS_SELECTOR, selectors["address"]).text
                        except: pass
                    
                    raw_leads.append({"Company": name, "Phone": phone, "Address": address, "Website": website_url})
                    
                    # Random Human Delay
                    time.sleep(random.uniform(min_wait/2, max_wait/2)) # Faster for initial pass
                    
                except Exception as e: pass
            
            driver.quit()
            driver = None
            
            if STOP_FLAG:
                self.log("Stopped by user.", "ERROR")
                return

            self.log(f"Collected {len(raw_leads)} unique potential leads.", "SUCCESS")
            
            # Phase 2: Enrichment
            self.log(f"\nPhase 2: Enriching Data...", "PHASE")
            
            final_leads = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
                # Add delay inside threads? No, just handle in extract function or globally
                # To keep it simple, we just rely on the network latency + threads
                future_to_lead = {executor.submit(process_single_lead, lead, self.log): lead for lead in raw_leads}
                
                for future in concurrent.futures.as_completed(future_to_lead):
                    if STOP_FLAG: break
                    try:
                        data = future.result()
                        final_leads.append(data)
                        time.sleep(random.uniform(min_wait, max_wait)) # Throttle threads slightly
                    except Exception as exc: pass

            # Phase 3: Save
            filename = f"leads_{term}_{loc}.csv".replace(" ", "_").replace(",", "")
            
            if is_strict:
                final_leads = [l for l in final_leads if l['Phone'] != "N/A" or l['Email'] != "N/A"]

            if final_leads:
                final_leads.sort(key=lambda x: (x['Email'] != "N/A", x['Phone'] != "N/A"), reverse=True)
                field_order = ["Company", "Phone", "Email", "Address", "Website", "Title", "Facebook", "Twitter", "Instagram", "LinkedIn"]
                
                with open(filename, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=field_order, extrasaction='ignore')
                    writer.writeheader()
                    writer.writerows(final_leads)
                
                count_emails = sum(1 for l in final_leads if l['Email'] != "N/A")
                self.log(f"\nPhase 3: Complete!", "PHASE")
                self.log(f"Saved {len(final_leads)} leads to {filename}", "SUCCESS")
                self.root.after(0, lambda: messagebox.showinfo("Done", f"Found {count_emails} Emails!\nSaved to {filename}"))
            else:
                self.log("No valid leads found.", "ERROR")

        except Exception as e:
            self.log(f"Error: {e}", "ERROR")
        finally:
            if driver: driver.quit()
            self.root.after(0, lambda: self.start_btn.config(state="normal"))
            self.status_var.set("Ready")

if __name__ == "__main__":
    root = tk.Tk()
    app = LeadHarvesterApp(root)
    root.mainloop()