import requests
import json
import time
import re

# ================= CONFIGURATION =================
# 1. Your User Agent (REQUIRED by GGG)
# CHANGED: Removed "OAuth" prefix to prevent 401 Unauthorized errors
HEADERS = {
    "User-Agent": "SniperScript/1.0 (contact: leonardrott@gmail.com)"
}

# 2. League
LEAGUE = "Standard" 

# 3. Wanted Items
WANTED_ITEMS = {
    "Tabula Rasa": 10,     
    "Divine Orb": 100,     
}

# ================= HELPER FUNCTIONS =================

def get_latest_change_id():
    """
    Attempts to fetch the ID. If it fails (Cloudflare block), asks user manually.
    """
    print("Attempting to fetch latest Change ID from poe.ninja...")
    
    # Use generic browser headers for Ninja to try and bypass Cloudflare
    ninja_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    
    try:
        r = requests.get("https://poe.ninja/api/Data/GetStats", headers=ninja_headers, timeout=10)
        if r.status_code == 200:
            data = r.json()
            change_id = data['next_change_id']
            print(f"Success! Starting at ID: {change_id}")
            return change_id
        else:
            print(f"Ninja returned status code: {r.status_code}")
    except Exception as e:
        print(f"Could not auto-fetch ID: {e}")

    # === FALLBACK: MANUAL INPUT ===
    print("\n[!] Auto-fetch failed (likely Cloudflare protection).")
    print("Please go to: https://poe.ninja/stats")
    print("Look for the text 'Next Change ID' (it's a long string of numbers/letters).")
    return input("Paste the Next Change ID here: ").strip()

def parse_price(note):
    if not note:
        return None, None
    # Regex to find patterns like "~b/o 5 chaos"
    match = re.search(r'~(?:price|b/o)\s+([\d\.]+)\s+([a-zA-Z]+)', note)
    if match:
        try:
            amount = float(match.group(1))
            currency = match.group(2).lower()
            return amount, currency
        except ValueError:
            return None, None
    return None, None

def generate_whisper(account_name, last_char_name, item_name, amount, currency, stash_tab_name, left, top):
    return (f"@{last_char_name} Hi, I would like to buy your {item_name} listed for {amount} {currency} in "
            f"{LEAGUE} (stash tab \"{stash_tab_name}\"; position: left {left}, top {top})")

# ================= MAIN LOOP =================

def start_sniping():
    next_id = get_latest_change_id()
    
    if not next_id or len(next_id) < 5:
        print("Error: Invalid Change ID. Exiting.")
        return

    print(f"\n--- SNIPER STARTED on ID: {next_id} ---")
    print(f"Watching for: {list(WANTED_ITEMS.keys())}")
    print("Press Ctrl+C to stop.\n")

    while True:
        try:
            url = f"https://api.pathofexile.com/public-stash-tabs?id={next_id}"
            response = requests.get(url, headers=HEADERS, timeout=10)
            
            if response.status_code == 429:
                print("Rate limited by GGG! Sleeping for 60 seconds...")
                time.sleep(60)
                continue
            
            if response.status_code != 200:
                print(f"API Error {response.status_code}: {response.text[:100]}")
                time.sleep(5)
                continue

            try:
                data = response.json()
            except json.JSONDecodeError:
                print("Error decoding JSON from GGG.")
                time.sleep(1)
                continue

            # Check if next_change_id exists in response
            if 'next_change_id' not in data:
                print("Error: Response missing 'next_change_id'. Retrying same ID...")
                time.sleep(2)
                continue
            
            # Update ID for next loop
            next_id = data['next_change_id']
            
            # Process stashes
            stashes = data.get('stashes', [])
            
            # Optional: Print a dot to show it's working
            print(".", end="", flush=True)

            for stash in stashes:
                if stash.get('lastCharacterName') is None:
                    continue
                    
                for item in stash.get('items', []):
                    if item.get('league') != LEAGUE:
                        continue
                        
                    item_name = item.get('typeLine') 
                    
                    if item_name in WANTED_ITEMS:
                        note = item.get('note')
                        price_amount, price_currency = parse_price(note)
                        
                        if price_currency == "chaos" and price_amount:
                            max_price = WANTED_ITEMS[item_name]
                            if price_amount <= max_price:
                                print("\n\n>>> SNIPE FOUND! <<<")
                                whisper = generate_whisper(
                                    stash.get('accountName'),
                                    stash.get('lastCharacterName'),
                                    item_name,
                                    price_amount,
                                    price_currency,
                                    stash.get('stash'),
                                    item.get('x'),
                                    item.get('y')
                                )
                                print(f"Item: {item_name} | Price: {price_amount}c")
                                print(whisper)
                                print("-" * 50)
            
            time.sleep(0.8) # Respect GGG Rate Limits
            
        except KeyboardInterrupt:
            print("\nStopping sniper...")
            break
        except Exception as e:
            print(f"\nCrash error: {e}")
            time.sleep(5)

if __name__ == "__main__":
    start_sniping()