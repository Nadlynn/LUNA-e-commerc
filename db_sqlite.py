"""
LUNA db_sqlite.py v2.0 — Full integration with db_rekomendasi_produk schema
Tables mirrored from MySQL: kategori, sub_kategori, produk, rekomendasi, user_account
Extended with: users (auth), orders, addresses, messages, wishlist, notifications, user_settings
"""
import sqlite3, os, json, base64
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "luna.db")

# ── DB from uploaded SQL: category/subcategory taxonomy ───────────────────────
KATEGORI_MAP = {
    1:"Books", 2:"Sports", 3:"Clothing",
    4:"Electronics", 5:"Toys", 6:"Home & Kitchen", 7:"Beauty"
}
# id_subkategori → (id_kategori, nama_subkategori)
SUBKATEGORI_MAP = {
    101:(1,"Fiksi & Novel"),    102:(1,"Buku Pelajaran"),     103:(1,"Komik & Manga"),
    104:(4,"Gadget & Smartphone"),105:(4,"Laptop & PC"),      106:(4,"Aksesoris Elektronik"),
    107:(3,"Pakaian Pria"),     108:(3,"Pakaian Wanita"),     109:(3,"Sepatu & Sandal"),
    110:(6,"Living Room"),      111:(6,"Kamar Tidur"),         112:(6,"Peralatan Dapur"),
    113:(2,"Pakaian Olahraga"), 114:(2,"Alat Fitness"),        115:(2,"Sepakbola & Futsal"),
    116:(5,"Mainan Edukasi"),   117:(5,"Action Figure"),       118:(5,"Board Games"),
    119:(7,"Skincare"),         120:(7,"Bodycare"),            121:(7,"Kosmetik"),
}
# Category name → list of subcategory names
SUBCATEGORIES = {}
for sid,(kid,sname) in SUBKATEGORI_MAP.items():
    cat = KATEGORI_MAP.get(kid,"")
    if cat: SUBCATEGORIES.setdefault(cat,[]).append(sname)

# Luna's Indonesian categories → mapped to DB kategori names
LUNA_TO_DB_CAT = {
    "Elektronik":"Electronics","Fashion":"Clothing","Buku":"Books",
    "Outdoor":"Sports","Kecantikan":"Beauty","Kesehatan":"Sports",
    "Peralatan Dapur":"Home & Kitchen","Furnitur":"Home & Kitchen",
}

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=OFF")   # Allow migration
    return conn

def init_db():
    conn = get_conn()
    conn.executescript("""
    -- Mirrored from db_rekomendasi_produk.sql
    CREATE TABLE IF NOT EXISTS kategori (
        id_kategori   INTEGER PRIMARY KEY,
        nama_kategori TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS sub_kategori (
        id_subkategori   INTEGER PRIMARY KEY,
        id_kategori      INTEGER,
        nama_subkategori TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS user_account (
        user_id      TEXT PRIMARY KEY,
        user_age     REAL,
        user_gender  TEXT,
        user_location TEXT,
        device_type  TEXT
    );
    CREATE TABLE IF NOT EXISTS produk (
        product_id      TEXT PRIMARY KEY,
        id_subkategori  INTEGER,
        brand           TEXT,
        product_price   REAL,
        
        -- Extended fields for LUNA
        product_name    TEXT NOT NULL DEFAULT '',
        seller_id       TEXT NOT NULL DEFAULT '',
        seller_name     TEXT NOT NULL DEFAULT '',
        seller_province TEXT NOT NULL DEFAULT '',
        price_idr       INTEGER NOT NULL DEFAULT 0,
        discount_idr    INTEGER NOT NULL DEFAULT 0,
        stock           INTEGER NOT NULL DEFAULT 0,
        description     TEXT DEFAULT '',
        image_url       TEXT DEFAULT NULL,           -- ← TAMBAHKAN BARIS INI
        created_at      TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS rekomendasi (
        id_rekomendasi          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id                 TEXT,
        product_id              TEXT,
        session_duration_min    REAL,
        pages_viewed            REAL,
        time_of_day             TEXT,
        previous_purchases      REAL,
        user_rating             REAL,
        discount_applied        INTEGER,
        graph_similarity_score  REAL,
        federated_cluster_id    TEXT,
        local_model_accuracy    REAL,
        global_model_weight     REAL,
        personalization_factor  REAL,
        purchase_probability    REAL,
        recommended             INTEGER
    );

    -- LUNA-specific tables
    CREATE TABLE IF NOT EXISTS users (
        username     TEXT PRIMARY KEY,
        password     TEXT NOT NULL DEFAULT 'hashed',
        role         TEXT NOT NULL DEFAULT 'customer',
        name         TEXT NOT NULL,
        email        TEXT,
        province     TEXT DEFAULT '',
        status       TEXT DEFAULT 'active',
        created_at   TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS orders (
        id               TEXT PRIMARY KEY,
        buyer_username   TEXT NOT NULL,
        buyer_name       TEXT NOT NULL,
        buyer_province   TEXT DEFAULT '',
        product_id       TEXT NOT NULL,
        product_name     TEXT NOT NULL,
        category         TEXT DEFAULT '',
        subcategory      TEXT DEFAULT '',
        seller_username  TEXT DEFAULT '',
        seller_name      TEXT DEFAULT '',
        quantity         INTEGER DEFAULT 1,
        price            INTEGER DEFAULT 0,
        discount         INTEGER DEFAULT 0,
        shipping_cost    INTEGER DEFAULT 0,
        courier          TEXT DEFAULT 'JNE',
        status           TEXT DEFAULT 'Processing',
        rating           INTEGER DEFAULT 0,
        review           TEXT DEFAULT '',
        order_date       TEXT DEFAULT (date('now')),
        shipped_date     TEXT DEFAULT '',
        delivered_date   TEXT DEFAULT '',
        selected_variants TEXT DEFAULT '{}'
    );
    CREATE TABLE IF NOT EXISTS addresses (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        username    TEXT NOT NULL,
        label       TEXT DEFAULT 'Rumah',
        name        TEXT NOT NULL,
        phone       TEXT NOT NULL,
        address     TEXT NOT NULL,
        city        TEXT DEFAULT '',
        province    TEXT DEFAULT '',
        zip_code    TEXT DEFAULT '',
        is_default  INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS messages (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        from_user   TEXT NOT NULL,
        to_user     TEXT NOT NULL,
        from_name   TEXT NOT NULL,
        to_name     TEXT DEFAULT 'Admin LUNA',
        message     TEXT NOT NULL,
        is_read     INTEGER DEFAULT 0,
        created_at  TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS wishlist (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        username    TEXT NOT NULL,
        product_id  TEXT NOT NULL,
        UNIQUE(username, product_id)
    );
    CREATE TABLE IF NOT EXISTS notifications (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        username    TEXT NOT NULL,
        title       TEXT NOT NULL,
        body        TEXT NOT NULL,
        type        TEXT DEFAULT 'info',
        icon        TEXT DEFAULT 'fa-bell',
        color       TEXT DEFAULT 'tc',
        is_read     INTEGER DEFAULT 0,
        url         TEXT DEFAULT '',
        created_at  TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS user_settings (
        username    TEXT PRIMARY KEY,
        avatar_data TEXT DEFAULT '',
        theme       TEXT DEFAULT 'light',
        updated_at  TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS user_sessions (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        username         TEXT NOT NULL,
        session_start    TEXT DEFAULT (datetime('now')),
        pages_viewed     INTEGER DEFAULT 0,
        products_viewed  TEXT DEFAULT '[]',
        search_queries   TEXT DEFAULT '[]',
        time_of_day      TEXT DEFAULT 'Morning'
    );
    """)

    # Seed from db_rekomendasi_produk data
    _seed_kategori(conn)
    _seed_sub_kategori(conn)
    _seed_users(conn)

    conn.commit()
    conn.close()

def _seed_kategori(conn):
    for kid, kname in KATEGORI_MAP.items():
        conn.execute("INSERT OR IGNORE INTO kategori (id_kategori, nama_kategori) VALUES (?,?)", (kid, kname))

def _seed_sub_kategori(conn):
    for sid, (kid, sname) in SUBKATEGORI_MAP.items():
        conn.execute("INSERT OR IGNORE INTO sub_kategori (id_subkategori, id_kategori, nama_subkategori) VALUES (?,?,?)", (sid, kid, sname))

def _seed_users(conn):
    """Seed demo users into the users table."""
    demo = [
        ("admin",  "admin123",  "admin",    "Admin LUNA",      "admin@luna.id",  "DKI Jakarta"),
        ("seller", "seller123", "seller",   "Budi Santoso",    "budi@luna.id",   "Jawa Barat"),
        ("seller2","seller123", "seller",   "Hijab Fashion Jakarta","hijab@luna.id","DKI Jakarta"),
        ("user",   "user123",   "customer", "Dewi Rahayu",     "dewi@luna.id",   "Jawa Tengah"),
        ("user2",  "user123",   "customer", "Andi Pratama",    "andi@luna.id",   "DKI Jakarta"),
    ]
    for username, pwd, role, name, email, province in demo:
        conn.execute("""
            INSERT OR IGNORE INTO users (username,password,role,name,email,province,status)
            VALUES (?,?,?,?,?,?,'active')
        """, (username, pwd, role, name, email, province))

# ── AUTH ──────────────────────────────────────────────────────────────────────
def get_user(username):
    conn = get_conn()
    row  = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    conn.close()
    return dict(row) if row else None

def verify_login(username, password):
    """
    Login bisa pakai:
    - username biasa   (e.g. 'user', 'admin', 'seller')
    - User ID dataset  (e.g. 'U0001', 'u0001') → password = user_id lowercase
    """
    conn = get_conn()
    # Normalize: treat U0001 and u0001 as same username
    username_upper = username.upper()
    username_lower = username.lower()
    
    # Try: exact match OR upper/lower normalization, but password must match exactly
    row = conn.execute("""
        SELECT * FROM users 
        WHERE (username=? OR username=? OR username=?) 
          AND password=? 
          AND status='active'
        LIMIT 1
    """, (username, username_upper, username_lower, password)).fetchone()
    conn.close()
    if not row:
        return None
    result = dict(row)
    # If this is a user_account login (U0001 format), attach user_account data
    uname = result["username"]
    if uname.upper().startswith("U") and uname[1:].isdigit():
        conn2 = get_conn()
        ua = conn2.execute("SELECT * FROM user_account WHERE user_id=?", (uname.upper(),)).fetchone()
        conn2.close()
        if ua:
            result["user_account_id"] = ua["user_id"]
            result["user_gender"]     = ua["user_gender"]
            result["user_location"]   = ua["user_location"]
            result["device_type"]     = ua["device_type"]
            # Denormalize age
            result["user_age"]        = int(18 + float(ua["user_age"] or 0.5) * 42)
    return result

def create_user(username, password, role, name, email, province=""):
    conn = get_conn()
    try:
        conn.execute("INSERT INTO users (username,password,role,name,email,province) VALUES (?,?,?,?,?,?)",
                     (username, password, role, name, email, province))
        conn.commit()
        conn.close()
        return True
    except Exception:
        conn.close()
        return False

def update_user_profile(username, name, email, province):
    conn = get_conn()
    conn.execute("UPDATE users SET name=?,email=?,province=? WHERE username=?",
                 (name, email, province, username))
    conn.commit(); conn.close()

# ── SUBCATEGORIES (from DB) ───────────────────────────────────────────────────
def get_subcategories_for_category(luna_cat_name):
    """Get subcategories for a LUNA category name."""
    db_cat = LUNA_TO_DB_CAT.get(luna_cat_name, luna_cat_name)
    return SUBCATEGORIES.get(db_cat, SUBCATEGORIES.get(luna_cat_name, []))

def get_subkategori_id(luna_cat, subcat_name):
    """Get id_subkategori from luna category + subcategory name."""
    db_cat = LUNA_TO_DB_CAT.get(luna_cat, luna_cat)
    for sid, (kid, sname) in SUBKATEGORI_MAP.items():
        cat = KATEGORI_MAP.get(kid,"")
        if cat == db_cat and sname == subcat_name:
            return sid
    return None

# ── PRODUCTS (from DB) ────────────────────────────────────────────────────────
def get_seller_products(seller_username):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM produk WHERE seller_id=? ORDER BY created_at DESC",
                        (seller_username,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_product(seller_username, seller_name, seller_province, data):
    conn = get_conn()
    import random, string
    pid = "P" + ''.join(random.choices(string.digits, k=4))
    while conn.execute("SELECT 1 FROM produk WHERE product_id=?", (pid,)).fetchone():
        pid = "P" + ''.join(random.choices(string.digits, k=4))

    luna_cat = data.get("category","")
    subcat_name = data.get("subcategory","")
    id_sub = get_subkategori_id(luna_cat, subcat_name)

    conn.execute("""
        INSERT INTO produk (product_id,id_subkategori,brand,product_price,
                            product_name,seller_id,seller_name,seller_province,
                            price_idr,discount_idr,stock,description)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """, (pid, id_sub, data.get("brand",""), float(data.get("price",0))/1000000,
          data.get("name",""), seller_username, seller_name, seller_province,
          int(data.get("price",0)), int(data.get("discount",0)),
          int(data.get("stock",0)), data.get("description","")))
    conn.commit(); conn.close()
    return pid

def delete_product_db(product_id, seller_username):
    conn = get_conn()
    conn.execute("DELETE FROM produk WHERE product_id=? AND seller_id=?", (product_id, seller_username))
    conn.commit(); conn.close()

def update_product_db(product_id, seller_username, data):
    conn = get_conn()
    # Resolve category+subcategory → id_subkategori jika ada
    luna_cat    = data.get("category", "")
    subcat_name = data.get("subcategory", "")
    id_sub      = get_subkategori_id(luna_cat, subcat_name) if luna_cat else None

    if id_sub:
        conn.execute("""
            UPDATE produk
            SET product_name=?,price_idr=?,discount_idr=?,stock=?,description=?,id_subkategori=?
            WHERE product_id=? AND seller_id=?
        """, (data.get("name",""), int(data.get("price",0)), int(data.get("discount",0)),
              int(data.get("stock",0)), data.get("description",""),
              id_sub, product_id, seller_username))
    else:
        conn.execute("""
            UPDATE produk
            SET product_name=?,price_idr=?,discount_idr=?,stock=?,description=?
            WHERE product_id=? AND seller_id=?
        """, (data.get("name",""), int(data.get("price",0)), int(data.get("discount",0)),
              int(data.get("stock",0)), data.get("description",""),
              product_id, seller_username))
    conn.commit(); conn.close()

def update_stock_db(product_id, seller_username, stock):
    conn = get_conn()
    conn.execute("UPDATE produk SET stock=? WHERE product_id=? AND seller_id=?",
                 (stock, product_id, seller_username))
    conn.commit(); conn.close()

# ── RECOMMENDATION ENGINE (using rekomendasi table) ───────────────────────────
def get_recommendations_from_db(user_id=None, limit=8, subkat_id=None):
    """Query rekomendasi table from db_rekomendasi_produk."""
    conn = get_conn()
    if user_id and subkat_id:
        rows = conn.execute("""
            SELECT r.*, p.product_name, p.price_idr, p.discount_idr, p.stock,
                   p.id_subkategori, p.seller_name, p.seller_province,
                   s.nama_subkategori, k.nama_kategori
            FROM rekomendasi r
            LEFT JOIN produk p ON r.product_id = p.product_id
            LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
            LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
            WHERE r.recommended = 1 AND p.id_subkategori = ?
            ORDER BY r.purchase_probability DESC LIMIT ?
        """, (subkat_id, limit)).fetchall()
    elif user_id:
        rows = conn.execute("""
            SELECT r.*, p.product_name, p.price_idr, p.discount_idr, p.stock,
                   p.id_subkategori, p.seller_name, p.seller_province,
                   s.nama_subkategori, k.nama_kategori
            FROM rekomendasi r
            LEFT JOIN produk p ON r.product_id = p.product_id
            LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
            LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
            WHERE r.user_id = ? AND r.recommended = 1
            ORDER BY r.purchase_probability DESC LIMIT ?
        """, (user_id, limit)).fetchall()
    else:
        rows = conn.execute("""
            SELECT r.*, p.product_name, p.price_idr, p.discount_idr, p.stock,
                   p.id_subkategori, p.seller_name, p.seller_province,
                   s.nama_subkategori, k.nama_kategori
            FROM rekomendasi r
            LEFT JOIN produk p ON r.product_id = p.product_id
            LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
            LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
            WHERE r.recommended = 1
            ORDER BY r.purchase_probability DESC LIMIT ?
        """, (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def save_recommendation(user_id, product_id, session_data, scores):
    """Save a recommendation interaction to the rekomendasi table."""
    conn = get_conn()
    conn.execute("""
        INSERT INTO rekomendasi
        (user_id, product_id, session_duration_min, pages_viewed, time_of_day,
         previous_purchases, user_rating, discount_applied,
         graph_similarity_score, federated_cluster_id,
         local_model_accuracy, global_model_weight, personalization_factor,
         purchase_probability, recommended)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (user_id, product_id,
          session_data.get("session_duration_min",0),
          session_data.get("pages_viewed",0),
          session_data.get("time_of_day","Morning"),
          session_data.get("previous_purchases",0),
          session_data.get("user_rating",0),
          session_data.get("discount_applied",0),
          scores.get("graph_similarity_score",0),
          scores.get("federated_cluster_id","0"),
          scores.get("local_model_accuracy",0),
          scores.get("global_model_weight",0),
          scores.get("personalization_factor",0),
          scores.get("purchase_probability",0),
          1 if scores.get("purchase_probability",0) > 0.5 else 0))
    conn.commit(); conn.close()

def get_user_rekom_history(user_id):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM rekomendasi WHERE user_id=? ORDER BY id_rekomendasi DESC LIMIT 20", (user_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ── ORDERS ────────────────────────────────────────────────────────────────────
def create_order(buyer_username, buyer_name, buyer_province, item, kurir, shipping_cost, seller_username="", selected_variants=None):
    conn = get_conn()
    import random
    oid = "ORD-" + str(random.randint(100,999))
    while conn.execute("SELECT 1 FROM orders WHERE id=?", (oid,)).fetchone():
        oid = "ORD-" + str(random.randint(100,999))
    # Ambil harga: prioritaskan price_idr (field dari tabel produk), fallback ke price/net_price
    price_val    = item.get("price_idr") or item.get("price") or item.get("net_price") or 0
    discount_val = item.get("discount_idr") or item.get("discount") or 0
    conn.execute("""
        INSERT INTO orders
        (id,buyer_username,buyer_name,buyer_province,product_id,product_name,
         category,subcategory,seller_username,seller_name,quantity,price,discount,
         shipping_cost,courier,status,selected_variants)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'Processing',?)
    """, (oid, buyer_username, buyer_name, buyer_province,
          item.get("product_id",""), item.get("product_name",""),
          item.get("category",""), item.get("subcategory",""),
          seller_username, item.get("seller_name",""),
          item.get("quantity",1), int(price_val), int(discount_val),
          shipping_cost, kurir, json.dumps(selected_variants or {})))
    conn.commit(); conn.close()
    add_notification(seller_username or "admin", "Pesanan Baru!",
        f"Pesanan {oid} dari {buyer_name}.", "order","fa-shopping-bag","tc","/seller/orders")
    return oid

def get_user_orders(buyer_username):
    conn = get_conn()
    rows = conn.execute("""
        SELECT o.*,
               COALESCE(NULLIF(o.price,0), p.price_idr, 0) as price,
               p.image_url, k.nama_kategori as category_name
        FROM orders o
        LEFT JOIN produk p ON o.product_id = p.product_id
        LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
        WHERE o.buyer_username=?
        ORDER BY o.order_date DESC
    """, (buyer_username,)).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        if not d.get("category"):
            d["category"] = d.get("category_name", "")
        result.append(d)
    return result

def get_seller_orders_db(seller_username, seller_name=""):
    conn = get_conn()
    rows = conn.execute("""
        SELECT * FROM orders WHERE seller_username=? OR seller_name LIKE ?
        ORDER BY order_date DESC
    """, (seller_username, f"%{seller_name}%")).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_all_orders_db():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM orders ORDER BY order_date DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]

def update_order_status(order_id, new_status, actor_username=""):
    conn = get_conn()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if order:
        conn.execute("UPDATE orders SET status=? WHERE id=?", (new_status, order_id))
        conn.commit()
        o = dict(order)
        buyer = o.get("buyer_username","")
        if new_status == "Shipped":
            add_notification(buyer,"Pesanan Dikirim!",f"Pesanan {order_id} sedang dikirim.","order","fa-truck","tc","/profile")
        elif new_status == "Delivered":
            add_notification(buyer,"Pesanan Tiba!",f"Pesanan {order_id} telah tiba.","order","fa-star","warn","/profile")
    conn.close()

def mark_order_received(order_id, buyer_username):
    conn = get_conn()
    order = conn.execute("SELECT * FROM orders WHERE id=? AND buyer_username=?", (order_id, buyer_username)).fetchone()
    if order:
        conn.execute("UPDATE orders SET status='Delivered', delivered_date=date('now') WHERE id=?", (order_id,))
        conn.commit()
        o = dict(order)
        add_notification(o.get("seller_username",""),"Pesanan Selesai!",
            f"Pesanan {order_id} diterima pembeli.","order","fa-check","sage","/seller/orders")
    conn.close()

# ── ADDRESSES ─────────────────────────────────────────────────────────────────
def get_addresses(username):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM addresses WHERE username=? ORDER BY is_default DESC, id ASC", (username,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_address_db(username, data):
    conn = get_conn()
    is_default = 1 if data.get("is_default") else 0
    count = conn.execute("SELECT COUNT(*) FROM addresses WHERE username=?", (username,)).fetchone()[0]
    if count == 0: is_default = 1
    if is_default:
        conn.execute("UPDATE addresses SET is_default=0 WHERE username=?", (username,))
    conn.execute("INSERT INTO addresses (username,label,name,phone,address,city,province,zip_code,is_default) VALUES (?,?,?,?,?,?,?,?,?)",
        (username, data.get("label","Rumah"), data.get("name",""),
         data.get("phone",""), data.get("address",""),
         data.get("city",""), data.get("province",""),
         data.get("zip",""), is_default))
    conn.commit(); conn.close()

def edit_address_db(addr_id, username, data):
    conn = get_conn()
    is_default = 1 if data.get("is_default") else 0
    if is_default:
        conn.execute("UPDATE addresses SET is_default=0 WHERE username=?", (username,))
    conn.execute("UPDATE addresses SET label=?,name=?,phone=?,address=?,city=?,province=?,zip_code=?,is_default=? WHERE id=? AND username=?",
        (data.get("label","Rumah"), data.get("name",""), data.get("phone",""),
         data.get("address",""), data.get("city",""), data.get("province",""),
         data.get("zip",""), is_default, addr_id, username))
    conn.commit(); conn.close()

def delete_address_db(addr_id, username):
    conn = get_conn()
    conn.execute("DELETE FROM addresses WHERE id=? AND username=?", (addr_id, username))
    conn.commit(); conn.close()

# ── MESSAGES ──────────────────────────────────────────────────────────────────
def save_message(from_user, to_user, from_name, message, to_name="Admin LUNA"):
    conn = get_conn()
    conn.execute("INSERT INTO messages (from_user,to_user,from_name,to_name,message) VALUES (?,?,?,?,?)",
                 (from_user, to_user, from_name, to_name, message))
    conn.commit(); conn.close()

def get_conversation(username, other_user="admin"):
    conn = get_conn()
    rows = conn.execute("""
        SELECT * FROM messages
        WHERE (from_user=? AND to_user=?) OR (from_user=? AND to_user=?) OR to_user='all'
        ORDER BY created_at ASC
    """, (username, other_user, other_user, username)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_conversations_for_admin():
    conn = get_conn()
    rows = conn.execute("""
        SELECT DISTINCT CASE WHEN from_user!='admin' THEN from_user ELSE to_user END as username
        FROM messages WHERE from_user!='all' AND to_user!='all'
        AND (from_user='admin' OR to_user='admin')
    """).fetchall()
    conn.close()
    users = list({r["username"] for r in rows if r["username"] not in ("admin","all","")})
    result = {}
    for u in users:
        conn2 = get_conn()
        msgs  = conn2.execute("""
            SELECT * FROM messages WHERE (from_user=? AND to_user='admin') OR (from_user='admin' AND to_user=?)
            ORDER BY created_at ASC
        """, (u, u)).fetchall()
        conn2.close()
        result[u] = [dict(m) for m in msgs]
    return result

def get_unread_count(username):
    conn = get_conn()
    count = conn.execute("SELECT COUNT(*) FROM messages WHERE to_user=? AND from_user='admin' AND is_read=0", (username,)).fetchone()[0]
    conn.close()
    return count

def mark_messages_read(username):
    conn = get_conn()
    conn.execute("UPDATE messages SET is_read=1 WHERE to_user=?", (username,))
    conn.commit(); conn.close()

# ── WISHLIST ──────────────────────────────────────────────────────────────────
def get_wishlist(username):
    conn = get_conn()
    rows = conn.execute("SELECT product_id FROM wishlist WHERE username=?", (username,)).fetchall()
    conn.close()
    return [r["product_id"] for r in rows]

def toggle_wishlist(username, product_id):
    conn = get_conn()
    existing = conn.execute("SELECT 1 FROM wishlist WHERE username=? AND product_id=?", (username, product_id)).fetchone()
    if existing:
        conn.execute("DELETE FROM wishlist WHERE username=? AND product_id=?", (username, product_id))
        action = "removed"
    else:
        conn.execute("INSERT OR IGNORE INTO wishlist (username,product_id) VALUES (?,?)", (username, product_id))
        action = "added"
    count = conn.execute("SELECT COUNT(*) FROM wishlist WHERE username=?", (username,)).fetchone()[0]
    conn.commit(); conn.close()
    return action, count

# ── NOTIFICATIONS ─────────────────────────────────────────────────────────────
def add_notification(username, title, body, ntype="info", icon="fa-bell", color="tc", url=""):
    if not username: return
    conn = get_conn()
    conn.execute("INSERT INTO notifications (username,title,body,type,icon,color,url) VALUES (?,?,?,?,?,?,?)",
                 (username, title, body, ntype, icon, color, url))
    conn.commit(); conn.close()

def get_notifications(username, limit=15):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM notifications WHERE username=? ORDER BY created_at DESC LIMIT ?",
                        (username, limit)).fetchall()
    conn.close()
    result = [dict(r) for r in rows]
    for n in result:
        n["time"] = n["created_at"][-8:-3] if n.get("created_at") else ""
    return result

def mark_notification_read(notification_id, username):
    conn = get_conn()
    if notification_id:
        conn.execute("UPDATE notifications SET is_read=1 WHERE id=? AND username=?", (notification_id, username))
    else:
        conn.execute("UPDATE notifications SET is_read=1 WHERE username=?", (username,))
    conn.commit(); conn.close()

def get_unread_notification_count(username):
    conn = get_conn()
    count = conn.execute("SELECT COUNT(*) FROM notifications WHERE username=? AND is_read=0", (username,)).fetchone()[0]
    conn.close()
    return count

# ── AVATAR ────────────────────────────────────────────────────────────────────
def save_avatar(username, base64_data):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO user_settings (username,avatar_data,updated_at) VALUES (?,?,datetime('now'))",
                 (username, base64_data))
    conn.commit(); conn.close()

def get_avatar(username):
    conn = get_conn()
    row  = conn.execute("SELECT avatar_data FROM user_settings WHERE username=?", (username,)).fetchone()
    conn.close()
    return row["avatar_data"] if row else ""

# ── USER SESSION TRACKING ─────────────────────────────────────────────────────
def log_user_session(username, pages_viewed=0, products_viewed=None, search_queries=None):
    conn = get_conn()
    hour = datetime.now().hour
    tod  = "Morning" if 5<=hour<12 else "Afternoon" if 12<=hour<17 else "Evening" if 17<=hour<21 else "Night"
    conn.execute("""
        INSERT INTO user_sessions (username,pages_viewed,products_viewed,search_queries,time_of_day)
        VALUES (?,?,?,?,?)
    """, (username, pages_viewed,
          json.dumps(products_viewed or []),
          json.dumps(search_queries or []),
          tod))
    conn.commit(); conn.close()

def get_user_session_stats(username):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM user_sessions WHERE username=? ORDER BY session_start DESC LIMIT 10",
                        (username,)).fetchall()
    conn.close()
    if not rows: return {}
    stats = {
        "avg_pages_viewed": sum(r["pages_viewed"] for r in rows) / len(rows),
        "session_count":    len(rows),
        "time_of_day":      rows[0]["time_of_day"] if rows else "Morning",
        "products_viewed":  json.loads(rows[0]["products_viewed"]) if rows else [],
    }
    return stats

# ── PURCHASE PROBABILITY ENGINE ───────────────────────────────────────────────
def compute_purchase_probability(user_activity: dict, product: dict) -> dict:
    """
    Full recommendation scoring engine matching db schema:
    Returns dict with all score components.
    """
    import math, random

    # 1. Graph-Based Similarity Score
    bought_cats  = user_activity.get("bought_categories", [])
    viewed_cats  = user_activity.get("viewed_categories", [])
    prod_cat     = product.get("category", "")
    if prod_cat in bought_cats:    graph_sim = 0.85 + random.uniform(0, 0.15)
    elif prod_cat in viewed_cats:  graph_sim = 0.45 + random.uniform(0, 0.3)
    else:                          graph_sim = random.uniform(0.05, 0.45)
    graph_sim = min(graph_sim, 1.0)

    # 2. Federated Cluster ID (province-based)
    user_prov  = user_activity.get("province","")
    seller_prov= product.get("seller_province","")
    if user_prov == seller_prov:
        cluster_id = "0.8888888888888888"
        fed_score  = 0.88
    elif user_prov:
        cluster_id = "0.4444444444444445"
        fed_score  = 0.44
    else:
        cluster_id = "0"
        fed_score  = 0.11

    # 3. Predictive Ranking Machine
    rating_norm = float(product.get("avg_rating",0)) / 5.0
    sold_norm   = min(float(product.get("total_sold",0)) / 100.0, 1.0)
    discount    = 1 if float(product.get("discount",0)) > 0 else 0
    pages_viewed= user_activity.get("pages_viewed", 0) / 10.0
    session_dur = user_activity.get("session_duration",0) / 60.0

    # Local model accuracy (based on data quality)
    local_acc = 0.3 + 0.6 * rating_norm + random.uniform(-0.05, 0.05)
    local_acc = max(0, min(1, local_acc))

    # Global model weight
    global_weight = 0.2 + 0.7 * sold_norm + random.uniform(-0.05, 0.05)
    global_weight = max(0, min(1, global_weight))

    # Personalization factor
    personalization = (0.4 * graph_sim + 0.3 * fed_score + 0.3 * rating_norm)
    personalization = max(0, min(1, personalization))

    # Final purchase probability (matches db formula)
    purchase_prob = (
        0.30 * rating_norm +
        0.20 * sold_norm +
        0.20 * graph_sim +
        0.15 * fed_score +
        0.08 * float(discount) +
        0.07 * pages_viewed
    )
    purchase_prob = max(0.05, min(0.99, purchase_prob + random.uniform(-0.02, 0.02)))

    is_recommended = 1 if purchase_prob > 0.5 else 0

    return {
        "graph_similarity_score":  round(graph_sim, 6),
        "federated_cluster_id":    cluster_id,
        "local_model_accuracy":    round(local_acc, 6),
        "global_model_weight":     round(global_weight, 6),
        "personalization_factor":  round(personalization, 6),
        "purchase_probability":    round(purchase_prob, 6),
        "purchase_probability_pct":round(purchase_prob * 100, 1),
        "recommended":             is_recommended,
        "discount_applied":        discount,
    }

# Initialize DB on import
init_db()
