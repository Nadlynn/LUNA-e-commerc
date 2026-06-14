"""
migrate_db.py — Import db_rekomendasi_produk.sql into luna.db
Run: python migrate_db.py <path_to_sql_file>
     python migrate_db.py  (uses default path ./db_rekomendasi_produk.sql)
"""
import sqlite3, re, sys, os, random

SQL_FILE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "db_rekomendasi_produk.sql")
DB_FILE  = os.path.join(os.path.dirname(__file__), "luna.db")

def read_sql(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read().replace("\r\n", "\n").replace("\r", "\n")

def parse_insert_values(sql_text, table_name):
    """Extract all INSERT rows for a given table from MySQL dump."""
    # Find the insert block for this table
    pattern = rf"insert\s+into\s+`{table_name}`\s*\([^)]+\)\s*values\s*([\s\S]+?);"
    match = re.search(pattern, sql_text, re.IGNORECASE)
    if not match:
        return []
    values_block = match.group(1)
    # Extract each row tuple
    rows = re.findall(r"\(([^()]+)\)", values_block)
    parsed = []
    for row in rows:
        # Split by comma, respecting quoted strings
        fields = []
        current = ""
        in_quote = False
        for ch in row:
            if ch == "'" and not in_quote:
                in_quote = True
                current += ch
            elif ch == "'" and in_quote:
                in_quote = False
                current += ch
            elif ch == "," and not in_quote:
                fields.append(current.strip())
                current = ""
            else:
                current += ch
        fields.append(current.strip())
        # Clean each field
        clean = []
        for f in fields:
            f = f.strip()
            if f.upper() == "NULL":
                clean.append(None)
            elif f.startswith("'") and f.endswith("'"):
                clean.append(f[1:-1].replace("\\'", "'"))
            else:
                try:    clean.append(float(f))
                except: clean.append(f)
        parsed.append(clean)
    return parsed

def migrate(sql_path, db_path):
    print(f"📂 SQL Source : {sql_path}")
    print(f"🗄️  DB Target  : {db_path}")
    print()

    sql = read_sql(sql_path)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys=OFF")

    # ── 1. KATEGORI ───────────────────────────────────────────────────────────
    print("Importing kategori...")
    rows = parse_insert_values(sql, "kategori")
    for row in rows:
        try:
            conn.execute("INSERT OR REPLACE INTO kategori (id_kategori, nama_kategori) VALUES (?,?)",
                         (int(row[0]), str(row[1])))
        except Exception as e:
            print(f"  skip: {e}")
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM kategori").fetchone()[0]
    print(f"  ✓ {len(rows)} rows → kategori ({n} total)\n")

    # ── 2. SUB_KATEGORI ───────────────────────────────────────────────────────
    print("Importing sub_kategori...")
    rows = parse_insert_values(sql, "sub_kategori")
    for row in rows:
        try:
            conn.execute("INSERT OR REPLACE INTO sub_kategori (id_subkategori, id_kategori, nama_subkategori) VALUES (?,?,?)",
                         (int(row[0]), int(row[1]) if row[1] else None, str(row[2])))
        except Exception as e:
            print(f"  skip: {e}")
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM sub_kategori").fetchone()[0]
    print(f"  ✓ {len(rows)} rows → sub_kategori ({n} total)\n")

    # ── 3. USER_ACCOUNT ───────────────────────────────────────────────────────
    print("Importing user_account...")
    rows = parse_insert_values(sql, "user_account")
    inserted = 0
    for row in rows:
        try:
            conn.execute("INSERT OR REPLACE INTO user_account (user_id,user_age,user_gender,user_location,device_type) VALUES (?,?,?,?,?)",
                         (str(row[0]),
                          float(row[1]) if row[1] is not None else None,
                          str(row[2]) if row[2] else None,
                          str(row[3]) if row[3] else None,
                          str(row[4]) if row[4] else None))
            inserted += 1
        except Exception as e:
            pass
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM user_account").fetchone()[0]
    print(f"  ✓ {inserted} rows → user_account ({n} total)\n")

    # ── 4. PRODUK ─────────────────────────────────────────────────────────────
    print("Importing produk...")
    rows = parse_insert_values(sql, "produk")
    inserted = 0
    # Product name templates by subcategory ID
    NAME_TEMPLATES = {
        101: ["Novel {brand}","Buku Fiksi {brand}","Cerita Rakyat {brand}"],
        102: ["Buku Pelajaran {brand}","Modul Belajar {brand}","Buku Referensi {brand}"],
        103: ["Komik {brand}","Manga {brand}","Comic Strip {brand}"],
        104: ["Smartphone {brand}","HP Android {brand}","Earphone {brand}","Powerbank {brand}"],
        105: ["Laptop {brand}","Notebook {brand}","Mouse Wireless {brand}"],
        106: ["Kabel Data {brand}","Charger {brand}","USB Hub {brand}","Holder HP {brand}"],
        107: ["Kemeja Pria {brand}","Kaos {brand}","Polo Shirt {brand}","Jaket {brand}"],
        108: ["Blouse {brand}","Dress Casual {brand}","Atasan Wanita {brand}","Tunik {brand}"],
        109: ["Sneakers {brand}","Sandal {brand}","Sepatu Kerja {brand}","Slip On {brand}"],
        110: ["Sofa {brand}","Karpet {brand}","Lampu Hias {brand}","Bantal Sofa {brand}"],
        111: ["Bantal {brand}","Seprai {brand}","Guling {brand}","Sprei Set {brand}"],
        112: ["Panci {brand}","Wajan {brand}","Blender {brand}","Rice Cooker {brand}"],
        113: ["Jersey {brand}","Legging {brand}","Baju Gym {brand}","Jaket Olahraga {brand}"],
        114: ["Dumbbell {brand}","Tali Skipping {brand}","Matras Yoga {brand}"],
        115: ["Bola Futsal {brand}","Sepatu Futsal {brand}","Kostum Bola {brand}"],
        116: ["Puzzle {brand}","Flashcard {brand}","Balok Kayu {brand}","Mainan Edukasi {brand}"],
        117: ["Action Figure {brand}","Figurin {brand}","Diecast {brand}"],
        118: ["Board Game {brand}","Kartu {brand}","Puzzle {brand}"],
        119: ["Serum {brand}","Toner {brand}","Sunscreen {brand}","Moisturizer {brand}"],
        120: ["Body Lotion {brand}","Sabun {brand}","Body Scrub {brand}"],
        121: ["Lipstik {brand}","Foundation {brand}","Blush On {brand}","Eyeshadow {brand}"],
    }
    PRICE_IDR = {
        1: (25000,150000), 2: (50000,500000), 3: (80000,600000),
        4: (50000,5000000), 5: (30000,300000), 6: (50000,800000), 7: (30000,500000),
    }
    SELLERS = [
        ("Toko Berkah Jakarta","DKI Jakarta"),("Warung Digital Bandung","Jawa Barat"),
        ("UMKM Jogja Store","DI Yogyakarta"),("Toko Maju Surabaya","Jawa Timur"),
        ("Sumber Rezeki Solo","Jawa Tengah"),("Fashion Indonesia","DKI Jakarta"),
        ("Elektronik Murah","Jawa Barat"),("Beauty Corner","DKI Jakarta"),
        ("Sport Center","Jawa Timur"),("Home Deco Store","Jawa Tengah"),
    ]
    # Build subkat→kategori map
    subkat_cat = {}
    for sid, kid, sname in conn.execute("SELECT id_subkategori,id_kategori,nama_subkategori FROM sub_kategori").fetchall():
        subkat_cat[sid] = kid
    for row in rows:
        pid   = str(row[0])
        sub_id= int(row[1]) if row[1] is not None else None
        brand = str(row[2]) if row[2] else "Brand"
        price_norm = float(row[3]) if row[3] is not None else 0.5
        cat_id = subkat_cat.get(sub_id, 6)
        pr_range = PRICE_IDR.get(cat_id, (50000,500000))
        price_idr = int(pr_range[0] + price_norm * (pr_range[1]-pr_range[0]))
        discount  = random.choice([0,0,0,int(price_idr*0.1),int(price_idr*0.2)])
        stock     = random.randint(5,100)
        seller, province = random.choice(SELLERS)
        tmpls = NAME_TEMPLATES.get(sub_id, ["{brand} Produk"])
        name  = random.choice(tmpls).format(brand=brand)
        try:
            conn.execute("""INSERT OR REPLACE INTO produk
                (product_id,id_subkategori,brand,product_price,
                 product_name,seller_name,seller_province,
                 price_idr,discount_idr,stock)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (pid, sub_id, brand, price_norm,
                 name, seller, province, price_idr, discount, stock))
            inserted += 1
        except Exception as e:
            pass
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM produk").fetchone()[0]
    print(f"  ✓ {inserted} rows → produk ({n} total)\n")

    # ── 5. REKOMENDASI ────────────────────────────────────────────────────────
    print("Importing rekomendasi (1000 rows from ML model)...")
    # Find all insert rows using regex for the multi-value insert
    rek_pattern = re.compile(
        r"insert\s+into\s+`rekomendasi`\s*\([^)]+\)\s*values\s*([\s\S]+?);",
        re.IGNORECASE
    )
    m = rek_pattern.search(sql)
    inserted = 0
    if m:
        values_block = m.group(1)
        # Each row: (id, 'uid', 'pid', sess, pages, 'tod', prev, rating, disc, graph, 'fed', la, gw, pers, pp, rec)
        row_pat = re.compile(
            r"\((\d+),'([^']+)','([^']+)',([\d.]+),([\d.]+),'([^']+)',([\d.]+),([\d.]+),(\d+),([\d.]+),'([^']*)',([\d.]+),([\d.]+),([\d.]+),([\d.]+),(\d+)\)"
        )
        for row in row_pat.finditer(values_block):
            (rid,uid,pid,sess,pages,tod,prev_pur,u_rating,disc,
             graph,fed_id,local_acc,global_w,pers,pp,rec) = row.groups()
            try:
                conn.execute("""INSERT OR REPLACE INTO rekomendasi
                    (id_rekomendasi,user_id,product_id,session_duration_min,pages_viewed,
                     time_of_day,previous_purchases,user_rating,discount_applied,
                     graph_similarity_score,federated_cluster_id,local_model_accuracy,
                     global_model_weight,personalization_factor,purchase_probability,recommended)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (int(rid),uid,pid,float(sess),float(pages),tod,
                     float(prev_pur),float(u_rating),int(disc),
                     float(graph),fed_id,float(local_acc),float(global_w),
                     float(pers),float(pp),int(rec)))
                inserted += 1
            except Exception:
                pass
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM rekomendasi").fetchone()[0]
    print(f"  ✓ {inserted} rows → rekomendasi ({n} total)\n")

    # ── Summary ───────────────────────────────────────────────────────────────
    print("=" * 50)
    print("✅ Migration selesai! Ringkasan:")
    for t in ["kategori","sub_kategori","user_account","produk","rekomendasi","users"]:
        n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"   {t:20s} : {n:>6} baris")
    print("=" * 50)
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(SQL_FILE):
        print(f"❌ File tidak ditemukan: {SQL_FILE}")
        print("   Jalankan: python migrate_db.py <path_ke_file.sql>")
        sys.exit(1)
    if not os.path.exists(DB_FILE):
        # Init DB first
        sys.path.insert(0, os.path.dirname(__file__))
        import db_sqlite  # triggers init_db()
    migrate(SQL_FILE, DB_FILE)
