# #!/var/www/html/venv/bin/python3
import os
import sys
import requests
import time
import sqlite3
from playwright.sync_api import sync_playwright

# --- LOGIC PATH DINAMIS ---
# Mendapatkan direktori tempat script ini berada
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'pinterest_data.db')
DOWNLOAD_DIR = os.path.join(BASE_DIR, 'downloads')

# --- LOGIC DATABASE ---
def init_db():
    # Menggunakan DB_PATH yang dinamis
    conn = sqlite3.connect(DB_PATH, timeout=20)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS downloaded_pins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT,
            url TEXT UNIQUE,
            filename TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    return conn

def is_already_downloaded(conn, url):
    cursor = conn.cursor()
    cursor.execute('SELECT id FROM downloaded_pins WHERE url = ?', (url,))
    return cursor.fetchone() is not None

def save_to_db(conn, query, url, filename):
    try:
        cursor = conn.cursor()
        cursor.execute('INSERT INTO downloaded_pins (query, url, filename) VALUES (?, ?, ?)', 
                       (query, url, filename))
        conn.commit()
    except sqlite3.IntegrityError:
        pass

# --- CORE SCRAPER ---
def download_pinterest_images(query, limit):
    # Menggunakan DOWNLOAD_DIR yang dinamis
    if not os.path.exists(DOWNLOAD_DIR):
        os.makedirs(DOWNLOAD_DIR)

    db_conn = init_db()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        
        search_url = f"https://id.pinterest.com/search/pins/?q={query.replace(' ', '%20')}"
        print(f"\n[*] Membuka: {search_url}")
        
        page.goto(search_url)
        
        try:
            page.wait_for_selector('img.iFOUS5', timeout=60000) 
        except:
            print("[!] Pinterest butuh waktu lama untuk render. Mencoba lanjut...")

        downloaded_count = 0
        
        while downloaded_count < limit:
            images = page.query_selector_all('img.iFOUS5')
            if not images:
                time.sleep(2)
                continue

            for img in images:
                if downloaded_count >= limit:
                    break

                srcset = img.get_attribute('srcset')
                if not srcset: continue
                
                links = [link.strip().split(' ')[0] for link in srcset.split(',')]
                high_res_url = links[-1] 

                if is_already_downloaded(db_conn, high_res_url):
                    print(f"[SKIP-DB] Sudah: {high_res_url[:50]}...")
                    continue

                file_id = high_res_url.split('/')[-1]
                filename = f"{query.replace(' ', '_')}_{file_id}"
                
                # Path file juga dinamis
                file_full_path = os.path.join(DOWNLOAD_DIR, filename)

                if os.path.exists(file_full_path):
                    print(f"[SKIP-FILE] Sinkronisasi ke DB...")
                    save_to_db(db_conn, query, high_res_url, filename)
                    continue

                try:
                    print(f"[+] Downloading {downloaded_count+1}/{limit}: {high_res_url}")
                    img_data = requests.get(high_res_url, timeout=15).content
                    with open(file_full_path, 'wb') as f:
                        f.write(img_data)
                    
                    save_to_db(db_conn, query, high_res_url, filename)
                    downloaded_count += 1
                except Exception as e:
                    print(f"[!] Gagal: {e}")

            page.mouse.wheel(0, 3000)
            time.sleep(3) 

        print(f"\n[DONE] Selesai!")
        db_conn.close()
        browser.close()

if __name__ == "__main__":
    print(" Pinterest Scraper with SQLite ---")
    #keyword = input("Keyword: ")
    keyword = sys.argv[1] if len(sys.argv) > 1 else "eunha guardian tales"
    try:
        max_img = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    except:
        max_img = 5
    
    download_pinterest_images(keyword, max_img)
