import os
import requests
import time
import sqlite3
from playwright.sync_api import sync_playwright

# --- LOGIC DATABASE ---
def init_db():
    conn = sqlite3.connect('pinterest_data.db')
    cursor = conn.cursor()
    # Simpan URL dan nama filenya supaya unik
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
        pass # URL sudah ada

# --- CORE SCRAPER ---
def download_pinterest_images(query, limit):
    download_path = 'downloads'
    if not os.path.exists(download_path):
        os.makedirs(download_path)

    # Inisialisasi DB
    db_conn = init_db()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False) # Biar kelihatan prosesnya
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        
        search_url = f"https://id.pinterest.com/search/pins/?q={query.replace(' ', '%20')}"
        print(f"\n[*] Membuka: {search_url}")
        
        page.goto(search_url)
        
        # Timeout dibikin lama karena render berat
        try:
            page.wait_for_selector('img.iFOUS5', timeout=60000) 
        except:
            print("[!] Pinterest butuh waktu lama untuk render. Mencoba lanjut...")

        downloaded_count = 0
        
        while downloaded_count < limit:
            # Seleksi gambar
            images = page.query_selector_all('img.iFOUS5')
            
            if not images:
                time.sleep(2) # Tunggu render
                continue

            for img in images:
                if downloaded_count >= limit:
                    break

                srcset = img.get_attribute('srcset')
                if not srcset: continue
                
                # Ambil URL kualitas tertinggi
                links = [link.strip().split(' ')[0] for link in srcset.split(',')]
                high_res_url = links[-1] 

                # 1. CEK DI DATABASE
                if is_already_downloaded(db_conn, high_res_url):
                    print(f"[SKIP-DB] Sudah pernah didownload sebelumnya: {high_res_url[:50]}...")
                    continue

                # 2. CEK DI FOLDER (Double Check)
                file_id = high_res_url.split('/')[-1]
                filename = f"{query.replace(' ', '_')}_{file_id}"
                file_full_path = os.path.join(download_path, filename)

                if os.path.exists(file_full_path):
                    print(f"[SKIP-FILE] File fisik ada tapi belum di DB. Sinkronisasi...")
                    save_to_db(db_conn, query, high_res_url, filename)
                    continue

                # 3. PROSES DOWNLOAD
                try:
                    print(f"[+] Downloading {downloaded_count+1}/{limit}: {high_res_url}")
                    img_data = requests.get(high_res_url, timeout=15).content
                    with open(file_full_path, 'wb') as f:
                        f.write(img_data)
                    
                    # Simpan ke Database setelah sukses
                    save_to_db(db_conn, query, high_res_url, filename)
                    downloaded_count += 1
                except Exception as e:
                    print(f"[!] Gagal: {e}")

            # Scroll untuk trigger lazy load
            page.mouse.wheel(0, 3000)
            time.sleep(3) 

        print(f"\n[DONE] Selesai! {downloaded_count} data baru diproses.")
        db_conn.close()
        browser.close()

if __name__ == "__main__":
    print("--- Pinterest Scraper with SQLite ---")
    keyword = input("Keyword: ")
    try:
        max_img = int(input("Jumlah: "))
    except:
        max_img = 5
    
    download_pinterest_images(keyword, max_img)
