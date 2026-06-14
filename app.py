"""
LUNA v10 — Full DB Integration
All products, recommendations, users from luna.db
Report: Sistem Pencarian & Rekomendasi E-Commerce Multi-Kategori
"""
import os, json, base64, random
from datetime import datetime
from functools import wraps
from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash, jsonify, abort)

from db_sqlite import (
    get_conn, init_db,
    KATEGORI_MAP, SUBKATEGORI_MAP, SUBCATEGORIES, LUNA_TO_DB_CAT,
    get_subcategories_for_category, get_subkategori_id,
    verify_login, create_user, get_user, update_user_profile,
    get_seller_products, add_product, delete_product_db,
    update_product_db, update_stock_db,
    create_order, get_user_orders, get_seller_orders_db, get_all_orders_db,
    update_order_status, mark_order_received,
    get_addresses, add_address_db, edit_address_db, delete_address_db,
    save_message, get_conversation, get_conversations_for_admin,
    get_unread_count, mark_messages_read,
    get_wishlist as db_get_wishlist,
    toggle_wishlist as db_toggle_wishlist,
    add_notification, get_notifications,
    mark_notification_read, get_unread_notification_count,
    save_avatar, get_avatar,
    compute_purchase_probability,
    get_recommendations_from_db, save_recommendation,
    log_user_session, get_user_session_stats,
)

# Real ML recommendation engine (TF-IDF + Cosine Similarity, sesuai laporan)
from recommendation_engine import (
    hybrid_recommend           as ml_hybrid_recommend,
    search_with_recommendation as ml_search,
    get_home_recommendations   as ml_home_recs,
    save_user_interaction      as ml_track,
    get_user_viewed_products   as ml_get_viewed,
    preload                    as ml_preload,
)

# Warm model cache at startup
try:
    ml_preload()
    print("[LUNA] Recommendation engine loaded (TF-IDF + Cosine Similarity)")
except Exception as e:
    print(f"[LUNA] Engine preload warning: {e}")

# ── App ───────────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "luna-earth-2025-secure")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

# ── Jinja2 Globals ────────────────────────────────────────────────────────────
CAT_EMOJI = {
    "Books":"📚","Sports":"🏃","Clothing":"👗","Electronics":"💻",
    "Toys":"🧸","Home & Kitchen":"🍳","Beauty":"💄",
}
CAT_ID_MAP = {v:k for k,v in KATEGORI_MAP.items()}

@app.template_filter("rupiah")
def rupiah(v):
    try:    return "Rp {:,.0f}".format(float(v)).replace(",",".")
    except: return "Rp 0"

@app.template_filter("dateformat")
def dateformat(v, fmt="%d %b %Y"):
    if not v or str(v).strip() in ("","nan"): return "—"
    try:    return datetime.strptime(str(v)[:10], "%Y-%m-%d").strftime(fmt)
    except: return str(v)

def get_cat_emoji(cat): return CAT_EMOJI.get(cat,"📦")

app.jinja_env.globals.update(
    get_cat_emoji=get_cat_emoji,
    enumerate=enumerate, 
    range=range,
    SUBCATEGORIES=SUBCATEGORIES,
    KATEGORI_MAP=KATEGORI_MAP,
    # ... sisanya tetap
)

# ── Product Image Helper ─────────────────────────────────────────────────────
def get_product_image(product_name, category="", subkategori="", image_url=None):
    """Gunakan image_url dari DB jika ada, fallback ke foto kategori"""
    if image_url:
        return image_url
    cat = str(category).lower().strip()

    # Mapping langsung ke link gambar yang kamu berikan
    if cat == "books" or "buku" in cat:
        return "https://i.pinimg.com/736x/0c/75/30/0c7530ffcf771c3db1263da7a101ea29.jpg"
    
    elif cat == "sports" or "olahraga" in cat:
        return "https://i.pinimg.com/1200x/39/4a/85/394a8514c21be4c0fc80e3d2a9879019.jpg"
    
    elif cat == "clothing" or "fashion" in cat or "pakaian" in cat:
        return "https://i.pinimg.com/736x/df/0c/3c/df0c3c969fa851a6d770c3181cca38d5.jpg"
    
    elif cat == "electronics" or "elektronik" in cat:
        return "https://i.pinimg.com/736x/20/d2/10/20d2108ad4a73517ccfc3c9cff89db83.jpg"
    
    elif cat == "toys" or "mainan" in cat:
        return "https://i.pinimg.com/736x/89/92/dc/8992dcf6c434376b80788ed57b04838a.jpg"
    
    elif cat == "home & kitchen" or "kitchen" in cat or "home" in cat:
        return "https://i.pinimg.com/1200x/d4/6e/0c/d46e0cf14a0c4a6bd1d78a83db8cfa02.jpg"
    
    elif cat == "beauty" or "kecantikan" in cat:
        return "https://i.pinimg.com/1200x/9d/1e/91/9d1e917e7a91eff99de0ff89999b2e04.jpg"

    # Fallback jika kategori tidak terdeteksi
    return "https://picsum.photos/id/201/600/400"

# ── DB helpers ────────────────────────────────────────────────────────────────
def get_all_products(category_name=None, subcategory_name=None, q=None,
                     limit=None, sort="score"):
    """
    Core product query from luna.db.
    Returns list of product dicts with full info.
    """
    conn = get_conn()
    base_sql = """
        SELECT p.product_id, p.brand, p.product_price,
               p.product_name, p.seller_name, p.seller_province,
               p.price_idr, p.discount_idr, p.stock, p.image_url,
               s.id_subkategori, s.nama_subkategori,
               k.id_kategori, k.nama_kategori
        FROM produk p
        LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
        WHERE 1=1
    """
    params = []

    if category_name:
        # Map to DB category name if needed
        db_cat = LUNA_TO_DB_CAT.get(category_name, category_name)
        base_sql += " AND k.nama_kategori = ?"
        params.append(db_cat)

    if subcategory_name:
        base_sql += " AND s.nama_subkategori = ?"
        params.append(subcategory_name)

    if q:
        base_sql += " AND (p.product_name LIKE ? OR p.brand LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])

    rows = conn.execute(base_sql, params).fetchall()
    conn.close()

    products = [dict(r) for r in rows]

    # Add computed fields
    for p in products:
        p["net_price"]   = p["price_idr"] - p.get("discount_idr", 0)
        p["avg_rating"]  = round(p.get("product_price", 0) * 5, 1)   # normalized 0-1 → 0-5
        p["total_sold"]  = random.randint(10, 500)
        p["category"]    = p.get("nama_kategori", "")
        p["subcategory"] = p.get("nama_subkategori", "")

    if limit:
        products = products[:limit]
    return products

def get_category_count(category_name):
    """Hitung jumlah produk per kategori dari database"""
    try:
        conn = get_conn()
        db_cat = LUNA_TO_DB_CAT.get(category_name, category_name)
        count = conn.execute("""
            SELECT COUNT(*) 
            FROM produk p
            JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
            JOIN kategori k ON s.id_kategori = k.id_kategori
            WHERE k.nama_kategori = ?
        """, (db_cat,)).fetchone()[0]
        conn.close()
        return count
    except:
        return 0

app.jinja_env.globals.update(
    get_cat_emoji=get_cat_emoji,
    get_category_count=get_category_count,   # ← Sekarang aman
    get_product_image=get_product_image,
    enumerate=enumerate, 
    range=range,
    SUBCATEGORIES=SUBCATEGORIES,
    KATEGORI_MAP=KATEGORI_MAP,
    SUBKATEGORI_MAP=SUBKATEGORI_MAP,
)

def get_products_with_scores(products_or_activity, category_name=None, subcategory_name=None,
                             q=None, limit=None, user_id=None, province=""):
    """Score products using recommendation engine.
    products_or_activity: either a list of products (from get_all_products) or a user activity dict.
    """
    if isinstance(products_or_activity, list):
        # Already have the product list — just score them
        products = products_or_activity
        user_activity = {"province": province}
    else:
        # Legacy call: first arg is user activity dict, fetch products from DB
        user_activity = products_or_activity
        products = get_all_products(category_name, subcategory_name, q)
        province = user_activity.get("province", province)

    if not products:
        return []

    scored = []
    for p in products:
        scores = compute_purchase_probability({
            **user_activity,
            "avg_rating":      float(p.get("avg_rating",0)),
            "total_sold":      float(p.get("total_sold",0)),
            "seller_province": str(p.get("seller_province","")),
            "discount":        float(p.get("discount_idr",0)),
            "province":        province,
        }, {})
        p["purchase_probability"]     = scores["purchase_probability_pct"]
        p["purchase_probability_pct"] = scores["purchase_probability_pct"]
        p["graph_similarity_score"]   = scores["graph_similarity_score"]
        p["federated_cluster_id"]     = scores["federated_cluster_id"]
        p["local_model_accuracy"]     = scores["local_model_accuracy"]
        p["global_model_weight"]      = scores["global_model_weight"]
        p["personalization_factor"]   = scores["personalization_factor"]
        p["is_primary_rec"]           = scores["recommended"] == 1
        p["score"]                    = scores["purchase_probability"]
        p["discount"]                 = p.get("discount_idr",0)
        p["price"]                    = p.get("price_idr",0)
        scored.append(p)

    scored.sort(key=lambda x: x["purchase_probability"], reverse=True)
    return scored[:limit] if limit else scored

def build_user_activity(username, province="", user_account_id=None):
    """Build user activity context.
    If user_account_id given (e.g. U0001), use their real data from DB for ML personalization."""
    orders = get_user_orders(username)
    wl     = db_get_wishlist(username)
    
    # Default activity
    activity = {
        "province":           province,
        "bought_categories":  list({o.get("category","") for o in orders}),
        "viewed_categories":  [],
        "wishlist_count":     len(wl),
        "order_count":        len(orders),
        "pages_viewed":       random.uniform(0.1, 1.0),
        "session_duration":   random.uniform(1, 30),
        "user_account_id":    user_account_id or "",
    }
    
    # Enrich with real user_account data if available
    if user_account_id:
        conn = get_conn()
        ua = conn.execute(
            "SELECT * FROM user_account WHERE user_id=?", (user_account_id,)
        ).fetchone()
        conn.close()
        if ua:
            activity["user_gender"]   = ua["user_gender"] or ""
            activity["user_location"] = ua["user_location"] or ""
            activity["device_type"]   = ua["device_type"] or ""
            activity["user_age"]      = float(ua["user_age"] or 0.5) * 42 + 18
            # Also get their real rekomendasi history for collaborative filtering
            conn2 = get_conn()
            hist = conn2.execute("""
                SELECT DISTINCT k.nama_kategori
                FROM rekomendasi r
                JOIN produk p ON r.product_id=p.product_id
                JOIN sub_kategori s ON p.id_subkategori=s.id_subkategori
                JOIN kategori k ON s.id_kategori=k.id_kategori
                WHERE r.user_id=? ORDER BY r.purchase_probability DESC LIMIT 5
            """, (user_account_id,)).fetchall()
            conn2.close()
            if hist:
                activity["bought_categories"] = [r["nama_kategori"] for r in hist]
    return activity

def get_kpi():
    conn = get_conn()
    n_prod    = conn.execute("SELECT COUNT(*) FROM produk").fetchone()[0]
    n_users   = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    n_orders  = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    n_sellers = conn.execute("SELECT COUNT(DISTINCT seller_name) FROM produk WHERE seller_name!=''").fetchone()[0]
    n_rek     = conn.execute("SELECT COUNT(*) FROM rekomendasi").fetchone()[0]
    avg_pp    = conn.execute("SELECT AVG(purchase_probability) FROM rekomendasi").fetchone()[0] or 0
    conn.close()
    return {
        "total_products":    n_prod,
        "total_users":       n_users,
        "total_orders":      n_orders,
        "total_sellers":     n_sellers or 2,
        "total_rekom":       n_rek,
        "avg_pp":            round(avg_pp * 100, 1),
        "total_revenue":     sum([random.randint(50000,500000) for _ in range(n_orders or 5)]),
        "avg_rating":        4.2,
        "pending_sellers":   2,
        "blocked_users":     0,
    }

# ── Auth decorators ───────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user"):
            flash("Silakan login terlebih dahulu.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

def role_required(role):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            u = session.get("user")
            if not u: return redirect(url_for("login"))
            if u.get("role") != role: abort(403)
            return f(*args, **kwargs)
        return decorated
    return decorator

# ─────────────────────────────────────────────────────────────────────────────
#  LANDING & AUTH
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/preview")
def preview_landing():
    """Serves landing page preview (used by admin monitor, no redirect)."""
    kpi  = get_kpi()
    conn = get_conn()
    top_reks = conn.execute("""
        SELECT r.product_id, r.purchase_probability,
               p.product_name, p.price_idr, p.discount_idr,
               s.nama_subkategori, k.nama_kategori
        FROM rekomendasi r
        JOIN produk p ON r.product_id=p.product_id
        JOIN sub_kategori s ON p.id_subkategori=s.id_subkategori
        JOIN kategori k ON s.id_kategori=k.id_kategori
        WHERE r.recommended=1 AND p.product_name!=''
        ORDER BY r.purchase_probability DESC LIMIT 4
    """).fetchall()
    conn.close()
    landing_recs = []
    for r in top_reks:
        d = dict(r)
        d["category"]   = d.get("nama_kategori","")
        d["net_price"]  = d["price_idr"] - d.get("discount_idr",0)
        d["purchase_probability_pct"] = round(float(d["purchase_probability"])*100,1)
        landing_recs.append(d)
    categories = list(KATEGORI_MAP.values())
    trending   = get_all_products(limit=8)
    for p in trending:
        p["net_price"] = p.get("price_idr", 0) - p.get("discount_idr", 0)
        p["category"] = p.get("nama_kategori", "")
    for p in trending:
        p["total_sold"] = random.randint(50, 800)
        if "purchase_probability" not in p:
            p["purchase_probability_pct"] = random.randint(75, 98)
    return render_template("landing.html",
        kpi=kpi, trending=trending,
        landing_recs=landing_recs, categories=categories)

@app.route("/")
def root():
    if session.get("user"):
        r = session["user"].get("role","customer")
        if r == "seller": return redirect(url_for("seller_dashboard"))
        if r == "admin":  return redirect(url_for("admin_dashboard"))
        return redirect(url_for("home"))
    kpi     = get_kpi()
    # Get real DB products for landing sections
    trending = get_all_products(limit=4)
    # Enrich with simulated ratings
    for p in trending:
        p["purchase_probability"]     = round(random.uniform(60,96),1)
        p["purchase_probability_pct"] = p["purchase_probability"]
        p["is_primary_rec"]           = p["purchase_probability"] > 75
        p["discount"]                 = p.get("discount_idr",0)
        p["price"]                    = p.get("price_idr",0)
        p["category"]                 = p.get("nama_kategori","")
        p["avg_rating"]               = round(p.get("product_price",0)*5,1)
    # "Picked for you" section — top from rekomendasi table
    conn = get_conn()
    top_reks = conn.execute("""
        SELECT r.product_id, r.purchase_probability, r.graph_similarity_score,
               p.product_name, p.price_idr, p.discount_idr,
               s.nama_subkategori, k.nama_kategori
        FROM rekomendasi r
        JOIN produk p ON r.product_id = p.product_id
        JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        JOIN kategori k ON s.id_kategori = k.id_kategori
        WHERE r.recommended = 1 AND p.product_name != ''
        ORDER BY r.purchase_probability DESC
        LIMIT 4
    """).fetchall()
    conn.close()
    landing_recs = [dict(r) for r in top_reks]
    for r in landing_recs:
        r["category"]  = r.get("nama_kategori","")
        r["subcategory"]= r.get("nama_subkategori","")
        r["net_price"] = r["price_idr"] - r.get("discount_idr",0)
        r["purchase_probability_pct"] = round(r["purchase_probability"] * 100, 1)

    categories = list(KATEGORI_MAP.values())
    category_counts = {}
    for cat in categories:
        count = get_category_count(cat)
        category_counts[cat] = f"{count}+" if count > 0 else "100+"
    return render_template("landing.html",
        kpi=kpi, trending=trending,
        landing_recs=landing_recs, categories=categories)

@app.route("/login", methods=["GET","POST"])
def login():
    if session.get("user"): return redirect(url_for("root"))
    if request.method == "POST":
        username = request.form.get("username","").strip()  # preserve case for User IDs
        password = request.form.get("password","")
        db_user  = verify_login(username, password)
        if db_user:
            u = {k: db_user[k] for k in ("username","role","name","status")}
            u["email"]          = db_user.get("email","")
            u["province"]       = db_user.get("province","")
            # Attach user_account data if available (for ML personalization)
            u["user_account_id"]= db_user.get("user_account_id", username.upper() if username.upper().startswith("U") else "")
            u["user_gender"]    = db_user.get("user_gender","")
            u["user_location"]  = db_user.get("user_location","")
            u["device_type"]    = db_user.get("device_type","")
            u["user_age"]       = db_user.get("user_age","")
            session.clear()
            session["user"]     = u
            session["cart"]     = {}
            session["wishlist"] = db_get_wishlist(username) or []
            log_user_session(username)
            # Seed welcome notification
            if not get_notifications(username, 1):
                add_notification(username, "Selamat Datang di LUNA! 🌿",
                    f"Halo {u['name']}, temukan produk terbaik untukmu.",
                    "info","fa-star","tc","/home")
            flash(f"Selamat datang, {u['name']}! 🌿", "success")
            return redirect(url_for("root"))
        flash("Username atau password salah.", "danger")
    return render_template("auth/login.html")

@app.route("/signup", methods=["GET","POST"])
def signup():
    if request.method == "POST":
        username = request.form.get("username","").strip().lower()
        password = request.form.get("password","").strip()
        name     = request.form.get("name","").strip()
        email    = request.form.get("email","").strip()
        role     = request.form.get("role","customer")
        province = request.form.get("province","")
        if not all([username, password, name]):
            flash("Nama, username, dan password wajib diisi.", "warning")
            return redirect(url_for("signup"))
        if get_user(username):
            flash(f"Username '{username}' sudah digunakan.", "danger")
            return redirect(url_for("signup"))
        if create_user(username, password, role, name, email, province):
            add_notification(username,"Akun Berhasil Dibuat! 🎉",
                "Selamat bergabung di LUNA.","info","fa-user-plus","sage","/home")
            flash("Akun berhasil dibuat! Silakan login.", "success")
            return redirect(url_for("login"))
        flash("Gagal membuat akun. Coba lagi.", "danger")
    provinces = ["DKI Jakarta","Jawa Barat","Jawa Tengah","Jawa Timur",
                 "DI Yogyakarta","Banten","Sumatera Utara","Sumatera Selatan",
                 "Kalimantan Timur","Sulawesi Selatan","Bali","Riau"]
    return render_template("auth/signup.html", provinces=provinces)

@app.route("/logout")
def logout():
    session.clear()
    flash("Anda telah logout.", "info")
    return redirect(url_for("root"))

@app.route("/switch-account")
def switch_account():
    session.clear()
    return redirect(url_for("login"))

# ─────────────────────────────────────────────────────────────────────────────
#  CUSTOMER — HOME
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/home")
@login_required
def home():
    u         = session["user"]
    username  = u["username"]
    province  = u.get("province","")
    uid_account = u.get("user_account_id","")
    activity  = build_user_activity(username, province, user_account_id=uid_account)

    # Recommendations via pkl models (TF-IDF + Cosine + User Similarity)
    last_query = session.get("last_search_query", "")
    search_based = []
    if last_query:
        try:
            search_based = ml_search(
                query=last_query,
                user_id=uid_account,
                user_province=province,
                top_n=6
            )["results"][:6]
        except:
            search_based = []

    conn = get_conn()
    hybrid_results = ml_home_recs(uid_account, province, "top_rated",     6)
    near_results   = ml_home_recs(uid_account, province, "near_you",      6)
    collab_results = ml_home_recs(uid_account, province, "collaborative", 6)
    hist_results   = ml_home_recs(uid_account, province, "history",       6)
    conn.close()

    categories = list(KATEGORI_MAP.values())
    
    # Use hybrid model results if available
    top_rated_list = hybrid_results if hybrid_results else enrich(top_rows if top_rows else [])
    if hybrid_results:
        # Ensure compatibility fields
        for p in hybrid_results:
            if "purchase_probability_pct" not in p:
                p["purchase_probability_pct"] = p.get("purchase_probability", 0)
    
    return render_template("customer/home.html",
        user=u, 
        categories=categories,
        **{
            "search_based": search_based,      # ← BARU
            "top_rated": hybrid_results or [],
            "near_you": near_results or [],
            "collaborative": collab_results or [],
            "history_based": hist_results or [],
        },
        subcategories=SUBCATEGORIES,
        last_search_query=last_query
    )

# ─────────────────────────────────────────────────────────────────────────────
#  CUSTOMER — PRODUCTS (catalog with filter)
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/products")
@login_required
def products():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    sort = request.args.get("sort", "")
    page = int(request.args.get("page", 1))

    u = session.get("user", {})
    user_id = u.get("user_account_id") or u.get("username")
    province = u.get("province", "")

    # === AMBIL SEMUA PRODUK (prioritas utama) ===
    prods = get_all_products(
        category_name=category,
        q=q,
        sort=sort,
        limit=1000   # Naikkan sangat tinggi
    )

    # Hanya pakai ML jika pencarian spesifik
    if q and len(q) > 1:
        try:
            ml_result = ml_search(
                query=q,
                category=category,
                user_id=user_id,
                user_province=province,
                top_n=100
            )
            if ml_result.get("found") and ml_result.get("results"):
                prods = ml_result["results"]   # override dengan hasil ML
        except:
            pass

    # Enrich skor (dengan fallback)
    try:
        prods = get_products_with_scores(prods, user_id=user_id, province=province)
    except:
        try:
            prods = get_products_with_scores(prods)
        except:
            pass

    total = len(prods)

    # Pagination
    per_page = 48   # Naikkan jumlah per halaman
    start = (page - 1) * per_page
    prods = prods[start : start + per_page]

    # Kategori
    conn = get_conn()
    categories = [row[0] for row in conn.execute("SELECT DISTINCT nama_kategori FROM kategori ORDER BY nama_kategori").fetchall()]
    conn.close()

    return render_template("customer/products.html",
                           products=prods,
                           total=total,
                           q=q,
                           category=category,
                           sort=sort,
                           categories=categories,
                           page=page)

# ─────────────────────────────────────────────────────────────────────────────
#  PRODUCT DETAIL
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/products/<product_id>")
@login_required
def product_detail(product_id):
    conn = get_conn()
    row  = conn.execute("""
        SELECT p.*, s.nama_subkategori, k.nama_kategori
        FROM produk p
        LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
        WHERE p.product_id = ?
    """, (product_id,)).fetchone()
    if not row: abort(404)
    p = dict(row)

    # Get recommendation scores for this product
    rek = conn.execute("""
        SELECT AVG(purchase_probability) as pp,
               AVG(graph_similarity_score) as gs,
               AVG(federated_cluster_id) as fc,
               AVG(local_model_accuracy) as la,
               AVG(global_model_weight) as gw,
               AVG(personalization_factor) as pf,
               COUNT(DISTINCT user_id) as user_count
        FROM rekomendasi WHERE product_id = ?
    """, (product_id,)).fetchone()
    rk = dict(rek) if rek else {}

    # Related products — same subcategory
    related_rows = conn.execute("""
        SELECT p2.product_id, p2.product_name, p2.brand,
               p2.price_idr, p2.discount_idr, p2.seller_name,
               s.nama_subkategori, k.nama_kategori
        FROM produk p2
        JOIN sub_kategori s ON p2.id_subkategori = s.id_subkategori
        JOIN kategori k ON s.id_kategori = k.id_kategori
        WHERE p2.id_subkategori = ? AND p2.product_id != ? AND p2.product_name != ''
        LIMIT 4
    """, (p.get("id_subkategori"), product_id)).fetchall()
    conn.close()

    u        = session["user"]
    activity = build_user_activity(u["username"], u.get("province",""))
    scores   = compute_purchase_probability({
        **activity,
        "seller_province": p.get("seller_province",""),
        "discount": float(p.get("discount_idr",0)),
    }, {})

    p["category"]    = p.get("nama_kategori","")
    p["subcategory"] = p.get("nama_subkategori","")
    p["net_price"]   = p["price_idr"] - p.get("discount_idr",0)
    p["discount"]    = p.get("discount_idr",0)
    p["price"]       = p.get("price_idr",0)
    p["avg_rating"]  = round(p.get("product_price",0) * 5, 1)
    p["review_count"]= int(rk.get("user_count",0) or 0)
    p["total_sold"]  = random.randint(50,500)
    p["review"]      = ""
    p["purchase_probability_pct"] = scores["purchase_probability_pct"]
    p["graph_similarity_score"]   = rk.get("gs") or scores["graph_similarity_score"]
    p["federated_cluster_id"]     = rk.get("fc") or scores["federated_cluster_id"]
    p["local_model_accuracy"]     = rk.get("la") or scores["local_model_accuracy"]
    p["global_model_weight"]      = rk.get("gw") or scores["global_model_weight"]
    p["personalization_factor"]   = rk.get("pf") or scores["personalization_factor"]
    p["is_primary_rec"]           = scores["recommended"] == 1

    # Use hybrid model for related products (sesuai laporan)
    related = []
    try:
        ml_related = ml_hybrid_recommend(product_id, user_id=None, top_n=4)
        related = ml_related
    except Exception:
        for r in related_rows:
            d = dict(r)
            d["category"]    = d.get("nama_kategori","")
            d["subcategory"] = d.get("nama_subkategori","")
            d["net_price"]   = d["price_idr"] - d.get("discount_idr",0)
            related.append(d)

    subcats = SUBCATEGORIES.get(p["category"], [])
    # Track interaction so beranda updates after user views product
    try:
        ml_track(u["username"], product_id, "view")
    except Exception:
        pass
    return render_template("customer/detail.html",
        product=p, related=related, subcategories=subcats, user=u)

# ─────────────────────────────────────────────────────────────────────────────
#  WISHLIST
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/wishlist")
@login_required
def wishlist():
    username = session["user"]["username"]
    wl_ids   = db_get_wishlist(username)
    if not wl_ids:
        return render_template("customer/wishlist.html", products=[], wishlist=[])
    conn = get_conn()
    placeholders = ','.join('?' for _ in wl_ids)
    rows = conn.execute(f"""
        SELECT p.product_id, p.product_name, p.brand,
               p.price_idr, p.discount_idr, p.seller_name, p.image_url,
               s.nama_subkategori, k.nama_kategori
        FROM produk p
        JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        JOIN kategori k ON s.id_kategori = k.id_kategori
        WHERE p.product_id IN ({placeholders})
    """, wl_ids).fetchall()
    conn.close()
    wl_prods = []
    for r in rows:
        d = dict(r)
        d["category"]    = d.get("nama_kategori", "")
        d["subcategory"] = d.get("nama_subkategori", "")
        d["net_price"]   = d["price_idr"] - d.get("discount_idr", 0)
        d["price"]       = d["price_idr"]
        d["discount"]    = d.get("discount_idr", 0)
        d["avg_rating"]  = 4.5
        d["total_sold"]  = random.randint(20, 300)
        wl_prods.append(d)

    return render_template("customer/wishlist.html", 
                        products=wl_prods, 
                        wishlist=wl_ids,
                        items=wl_prods)

@app.route("/wishlist/toggle", methods=["POST"])
@login_required
def wishlist_toggle():
    pid = (request.json or {}).get("product_id","")
    if not pid: return jsonify({"ok":False})
    username = session["user"]["username"]
    action, count = db_toggle_wishlist(username, pid)
    session["wishlist"] = db_get_wishlist(username) or []
    session.modified = True
    return jsonify({"ok":True,"action":action,"count":count})

# ─────────────────────────────────────────────────────────────────────────────
#  CART
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/cart/add", methods=["POST"])
@login_required
def cart_add():
    pid = (request.json or {}).get("product_id","")
    qty = int((request.json or {}).get("quantity",1))
    if not pid: return jsonify({"ok":False})
    cart = session.get("cart",{})
    cart[pid] = cart.get(pid,0) + qty
    session["cart"]=cart; session.modified=True
    return jsonify({"ok":True,"cart_count":sum(cart.values())})

@app.route("/cart/remove", methods=["POST"])
@login_required
def cart_remove():
    pid = (request.json or {}).get("product_id","")
    cart = session.get("cart",{}); cart.pop(pid,None)
    session["cart"]=cart; session.modified=True
    return jsonify({"ok":True})

@app.route("/cart/data")
@login_required
def cart_data():
    cart = session.get("cart",{})
    conn = get_conn()
    items=[]; total=0
    for pid,qty in cart.items():
        row = conn.execute("""
            SELECT p.product_id, p.product_name, p.price_idr, p.discount_idr,
                   p.seller_name, p.image_url, k.nama_kategori
            FROM produk p
            JOIN sub_kategori s ON p.id_subkategori=s.id_subkategori
            JOIN kategori k ON s.id_kategori=k.id_kategori
            WHERE p.product_id=?
        """, (pid,)).fetchone()
        if row:
            r = dict(row)
            net = r["price_idr"] - r.get("discount_idr",0)
            sub = net * qty
            total += sub
            items.append({"product_id":pid,"product_name":r["product_name"],
                "category":r.get("nama_kategori",""),"seller_name":r["seller_name"],
                "image_url":r.get("image_url"),
                "net_price":net,"quantity":qty,"subtotal":sub})
    conn.close()
    return jsonify({"items":items,"total":total,"cart_count":sum(cart.values())})

@app.route("/buy-now", methods=["POST"])
@login_required
def buy_now():
    pid = (request.json or {}).get("product_id","")
    qty = int((request.json or {}).get("quantity",1))
    session["cart"]={pid:qty}; session.modified=True
    return jsonify({"ok":True,"redirect":"/checkout"})

# ─────────────────────────────────────────────────────────────────────────────
#  CHECKOUT & PAYMENT
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/checkout")
@login_required
def checkout():
    cart = session.get("cart",{})
    if not cart:
        flash("Keranjang kosong.","warning"); return redirect(url_for("products"))
    conn = get_conn()
    items=[]; total=0
    for pid,qty in cart.items():
        row = conn.execute("""
            SELECT p.*, s.nama_subkategori, k.nama_kategori
            FROM produk p
            JOIN sub_kategori s ON p.id_subkategori=s.id_subkategori
            JOIN kategori k ON s.id_kategori=k.id_kategori
            WHERE p.product_id=?
        """, (pid,)).fetchone()
        if row:
            r = dict(row)
            net = r["price_idr"] - r.get("discount_idr",0)
            sub = net * qty
            total += sub
            items.append({**r,"net_price":net,"quantity":qty,"subtotal":sub,
                "category":r.get("nama_kategori",""),
                "subcategory":r.get("nama_subkategori","")})
    conn.close()
    provinces = ["DKI Jakarta","Jawa Barat","Jawa Tengah","Jawa Timur",
                 "DI Yogyakarta","Banten","Sumatera Utara","Sumatera Selatan"]
    addresses = get_addresses(session["user"]["username"])
    return render_template("customer/checkout.html",
        items=items, total=total, provinces=provinces, addresses=addresses)

@app.route("/checkout/confirm", methods=["POST"])
@login_required
def checkout_confirm():
    cart = session.get("cart", {})
    u = session["user"]
    conn = get_conn()
    
    items = []
    total = 0
    shipping = 15000

    for pid, qty in cart.items():
        row = conn.execute("""
            SELECT p.*, k.nama_kategori, s.nama_subkategori
            FROM produk p
            JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
            JOIN kategori k ON s.id_kategori = k.id_kategori
            WHERE p.product_id = ?
        """, (pid,)).fetchone()
        
        if row:
            r = dict(row)
            net = r["price_idr"] - r.get("discount_idr", 0)
            sub = net * qty
            total += sub
            items.append({
                **r,
                "net_price": net,
                "quantity": qty,
                "subtotal": sub,
                "category": r.get("nama_kategori", ""),
                "subcategory": r.get("nama_subkategori", "")
            })

    conn.close()

    # Ambil data form
    kurir = request.form.get("kurir", "JNE Regular")
    shipping_prices = {
        "JNE Regular": 15000,
        "SiCepat Reguler": 12000,
        "J&T Express": 13000,
        "Pos Indonesia": 10000
    }
    shipping = shipping_prices.get(kurir, 15000)

    # Simpan pending order ke session
    pending_order = {
        "name": request.form.get("name", u["name"]),
        "phone": request.form.get("phone", ""),
        "address": request.form.get("address", ""),
        "city": request.form.get("city", ""),
        "province": request.form.get("province", u.get("province", "")),
        "kurir": kurir,
        "payment": request.form.get("payment", "QRIS"),
        "items": items,
        "subtotal": total,
        "shipping": shipping,
        "service": 2000,
        "grand_total": total + shipping + 2000,
        "order_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    session["pending_order"] = pending_order
    # Strip image_url dari items di session — terlalu besar untuk cookie (base64)
    # Image akan diambil ulang dari DB saat halaman payment dirender
    for item in session["pending_order"]["items"]:
        item.pop("image_url", None)
    session.pop("cart", None)
    session.modified = True
    # Order disimpan ke DB hanya setelah pembayaran dikonfirmasi di /payment/confirm
    return redirect(url_for("payment"))

@app.route("/payment")
@login_required
def payment():
    order = session.get("pending_order")
    if not order:
        flash("Tidak ada pesanan aktif.","warning"); return redirect(url_for("home"))
    return render_template("customer/payment.html",
        order=order, items=order.get("items",[]),
        subtotal=order.get("subtotal",0),
        shipping=order.get("shipping",15000),
        service=order.get("service",2000),
        grand_total=order.get("grand_total",0))

@app.route("/payment/confirm", methods=["POST"])
@login_required
def payment_confirm():
    order = session.pop("pending_order",{})
    u     = session["user"]
    for item in order.get("items",[]):
        oid = create_order(
            u["username"], u["name"], order.get("province",""),
            item, order.get("kurir","JNE"), order.get("shipping",15000),
            seller_username=item.get("seller_id", ""),
        )
    add_notification(u["username"],"Pembayaran Berhasil! 🎉",
        "Pesanan sedang diproses penjual.","order","fa-check-circle","sage","/profile")
    session.modified=True
    flash("Pembayaran berhasil! Pesanan sedang diproses.", "success")
    return redirect(url_for("payment_success"))

@app.route("/payment/success")
@login_required
def payment_success():
    return render_template("customer/payment_success.html")

@app.route("/orders/<order_id>/received", methods=["POST"])
@login_required
def order_received(order_id):
    mark_order_received(order_id, session["user"]["username"])
    flash("Pesanan dikonfirmasi diterima! 🎉","success")
    return redirect(url_for("profile"))

# ─────────────────────────────────────────────────────────────────────────────
#  PROFILE
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/profile", methods=["GET","POST"])
@login_required
def profile():
    u         = session["user"]
    role      = u.get("role","customer")
    provinces = ["DKI Jakarta","Jawa Barat","Jawa Tengah","Jawa Timur",
                 "DI Yogyakarta","Banten","Sumatera Utara","Sumatera Selatan"]
    orders    = get_user_orders(u["username"]) if role == "customer" else []
    addresses = get_addresses(u["username"])
    avatar    = get_avatar(u["username"])

    if request.method == "POST":
        action = request.form.get("action","update_info")
        if action == "update_info":
            u["name"]     = request.form.get("name", u["name"])
            u["email"]    = request.form.get("email", u["email"])
            u["province"] = request.form.get("province", u.get("province",""))
            session["user"] = u; session.modified=True
            update_user_profile(u["username"], u["name"], u["email"], u["province"])
            flash("Profil berhasil diperbarui.","success")
        elif action == "upload_avatar":
            file = request.files.get("avatar")
            if file and file.filename:
                data = base64.b64encode(file.read()).decode()
                mime = file.content_type or "image/jpeg"
                avatar = f"data:{mime};base64,{data}"
                save_avatar(u["username"], avatar)
                flash("Foto profil berhasil diperbarui.","success")
        return redirect(url_for("profile"))

    return render_template("customer/profile.html",
        user=u, role=role, orders=orders,
        provinces=provinces, addresses=addresses, avatar=avatar)

# ─────────────────────────────────────────────────────────────────────────────
#  ADDRESS
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/address")
@login_required
def address_list():
    username  = session["user"]["username"]
    provinces = ["DKI Jakarta","Jawa Barat","Jawa Tengah","Jawa Timur",
                 "DI Yogyakarta","Banten","Sumatera Utara","Sumatera Selatan"]
    return render_template("customer/address.html",
        addresses=get_addresses(username), provinces=provinces)

@app.route("/address/add", methods=["GET","POST"])
@login_required
def address_add():
    if request.method == "GET": return redirect(url_for("address_list"))
    username = session["user"]["username"]
    add_address_db(username, {
        "label":    request.form.get("label","Rumah"),
        "name":     request.form.get("name", session["user"]["name"]),
        "phone":    request.form.get("phone",""),
        "address":  request.form.get("address",""),
        "city":     request.form.get("city",""),
        "province": request.form.get("province",""),
        "zip":      request.form.get("zip",""),
        "is_default": request.form.get("is_default") == "on",
    })
    flash("Alamat berhasil ditambahkan.","success")
    return redirect(url_for("address_list"))

@app.route("/address/edit/<int:addr_id>", methods=["POST"])
@login_required
def address_edit(addr_id):
    edit_address_db(addr_id, session["user"]["username"], {
        "label":    request.form.get("label","Rumah"),
        "name":     request.form.get("name",""),
        "phone":    request.form.get("phone",""),
        "address":  request.form.get("address",""),
        "city":     request.form.get("city",""),
        "province": request.form.get("province",""),
        "zip":      request.form.get("zip",""),
        "is_default": request.form.get("is_default") == "on",
    })
    flash("Alamat berhasil diperbarui.","success")
    return redirect(url_for("address_list"))

@app.route("/address/delete/<int:addr_id>", methods=["POST"])
@login_required
def address_delete(addr_id):
    delete_address_db(addr_id, session["user"]["username"])
    flash("Alamat berhasil dihapus.","info")
    return redirect(url_for("address_list"))

@app.route("/address/data")
@login_required
def address_data():
    return jsonify(get_addresses(session["user"]["username"]))

# ─────────────────────────────────────────────────────────────────────────────
#  CHAT
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/chat")
@login_required
def chat():
    username = session["user"]["username"]
    other    = request.args.get("with","admin")
    raw_msgs = get_conversation(username, other)
    messages = [{"from":m["from_user"],"to":m["to_user"],"name":m["from_name"],
                 "text":m["message"],"ts":m["created_at"][-5:],"read":bool(m["is_read"])}
                for m in raw_msgs]
    mark_messages_read(username)
    partner_name = "Admin LUNA" if other=="admin" else other
    return render_template("customer/chat.html",
        messages=messages, partner=other, partner_name=partner_name)

@app.route("/chat/send", methods=["POST"])
@login_required
def chat_send():
    data = request.json or {}
    text = data.get("text","").strip()
    to   = data.get("to","admin")
    if not text: return jsonify({"ok":False,"error":"empty"})
    user = session["user"]
    save_message(user["username"], to, user["name"], text)
    add_notification(to, f"Pesan dari {user['name']}", text[:60],
        "message","fa-comment-alt","info",f"/chat?with={user['username']}")
    return jsonify({"ok":True,"message":{"from":user["username"],"name":user["name"],
        "text":text,"ts":datetime.now().strftime("%H:%M")}})

@app.route("/chat/messages")
@login_required
def chat_messages():
    username = session["user"]["username"]
    other    = request.args.get("with","admin")
    raw      = get_conversation(username, other)
    return jsonify([{"from":m["from_user"],"name":m["from_name"],
        "text":m["message"],"ts":m["created_at"][-5:]} for m in raw])

@app.route("/chat/admin")
@app.route("/admin/inbox")
@role_required("admin")
def chat_admin():
    grouped_raw = get_conversations_for_admin()
    grouped = {u: [{"from":m["from_user"],"to":m["to_user"],"name":m["from_name"],
        "text":m["message"],"ts":m["created_at"][-5:],"read":bool(m["is_read"])}
        for m in msgs] for u,msgs in grouped_raw.items()}
    return render_template("admin/chat.html", grouped=grouped)

@app.route("/chat/reply", methods=["POST"])
@role_required("admin")
def chat_reply():
    data    = request.json or {}
    to_user = data.get("to","")
    text    = data.get("text","").strip()
    if not text or not to_user: return jsonify({"ok":False})
    save_message("admin", to_user, "Admin LUNA", text)
    add_notification(to_user,"Balasan dari Admin LUNA", text[:60],
        "message","fa-reply","tc","/chat?with=admin")
    return jsonify({"ok":True,"message":{"from":"admin","name":"Admin LUNA",
        "text":text,"ts":datetime.now().strftime("%H:%M")}})

@app.route("/api/chat/unread")
@login_required
def api_chat_unread():
    return jsonify({"unread": get_unread_count(session["user"]["username"])})

# ─────────────────────────────────────────────────────────────────────────────
#  NOTIFICATIONS
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/notifications")
@login_required
def api_notifications():
    username = session["user"]["username"]
    notifs   = get_notifications(username, limit=15)
    unread   = get_unread_notification_count(username)
    return jsonify({"notifications":notifs,"unread":unread})

@app.route("/api/notifications/mark-read", methods=["POST"])
@login_required
def api_notifications_mark_read():
    nid = (request.json or {}).get("id")
    mark_notification_read(nid, session["user"]["username"])
    return jsonify({"ok":True})

# ─────────────────────────────────────────────────────────────────────────────
#  SEARCH API — Full 3-model pipeline per flowchart
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/search")
@login_required
def api_search():
    q       = request.args.get("q", "").strip()
    cat     = request.args.get("category", "")
    subcat  = request.args.get("subcategory", "")

    u = session.get("user")
    if not u:
        return jsonify({"found": False, "results": []})

    user_id   = u.get("user_account_id") or u.get("username")
    province  = u.get("province", "")

    # Simpan last search query
    if q:
        session['last_search_query'] = q
        session.modified = True

    # Jika user tidak mengetik apapun (hanya klik search icon)
    # → Tampilkan rekomendasi personal
    if not q and not cat and not subcat:
        try:
            result = ml_home_recs(
                user_id=user_id, 
                province=province, 
                rec_type="personal", 
                top_n=12
            )
            return jsonify(result)
        except:
            # fallback
            result = ml_search(query="", user_id=user_id, user_province=province, top_n=12)
            return jsonify(result)

    # Normal search dengan query
    result = ml_search(
        query=q,
        category=cat,
        subcategory=subcat,
        user_id=user_id,
        user_province=province,
        top_n=15,
    )

    # Log rekomendasi ke tabel rekomendasi (untuk improve ML)
    if result.get("found") and result.get("results"):
        for item in result["results"][:6]:
            try:
                save_recommendation(
                    username=u["username"],
                    product_id=item["product_id"],
                    user_context={
                        "session_duration_min": 0.5,
                        "pages_viewed": 1,
                        "time_of_day": datetime.now().strftime("%p"),
                        "previous_purchases": 0,
                        "user_rating": 0.5,
                        "discount_applied": 1 if item.get("discount_idr", 0) > 0 else 0,
                    },
                    model_scores={
                        "graph_similarity_score": item.get("graph_similarity_score", 0),
                        "federated_cluster_id": item.get("federated_cluster_id", "0"),
                        "purchase_probability": item.get("purchase_probability", 0) / 100,
                        "personalization_factor": item.get("personalization_factor", 0),
                    }
                )
            except:
                pass

    return jsonify(result)

@app.route("/api/recommendations")
@login_required
def api_recommendations():
    u        = session["user"]
    activity = build_user_activity(u["username"], u.get("province",""))
    cat      = request.args.get("category","")
    prods    = get_products_with_scores(activity, category_name=cat, limit=8)
    return jsonify(prods)

# ─────────────────────────────────────────────────────────────────────────────
#  AVATAR
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/avatar", methods=["POST","GET"])
@login_required
def avatar_api():
    username = session["user"]["username"]
    if request.method == "GET":
        return jsonify({"avatar": get_avatar(username)})
    file = request.files.get("avatar")
    if not file or not file.filename:
        return jsonify({"ok":False})
    data   = base64.b64encode(file.read()).decode()
    mime   = file.content_type or "image/jpeg"
    avatar = f"data:{mime};base64,{data}"
    save_avatar(username, avatar)
    return jsonify({"ok":True,"avatar":avatar})

# ─────────────────────────────────────────────────────────────────────────────
#  SELLER
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/seller")
@role_required("seller")
def seller_dashboard():
    u   = session["user"]
    # DB-based orders
    db_orders = get_seller_orders_db(u["username"], u["name"])
    # DB-based products this seller added
    db_prods  = get_seller_products(u["username"])
    # KPIs
    total_orders  = len(db_orders)
    total_revenue = sum(o.get("price",0)*o.get("quantity",1) for o in db_orders)
    total_products= len(db_prods)
    # Notifications for seller
    notifs = get_notifications(u["username"], 5)
    unread = get_unread_notification_count(u["username"])
    return render_template("seller/dashboard.html",
        total_orders=total_orders, total_revenue=total_revenue,
        total_products=total_products, avg_rating=4.3,
        recent_orders=db_orders, inventory=db_prods,
        notifs=notifs, unread=unread)

@app.route("/seller/orders")
@role_required("seller")
def seller_orders():
    u   = session["user"]
    sf  = request.args.get("status","")
    orders = get_seller_orders_db(u["username"], u["name"])
    if sf: orders = [o for o in orders if o.get("status")==sf]
    statuses = ["Processing","Shipped","Delivered","Cancelled"]
    return render_template("seller/orders.html",
        orders=orders, statuses=statuses, status_filter=sf)

@app.route("/seller/orders/<order_id>/update", methods=["POST"])
@role_required("seller")
def seller_update_order(order_id):
    new_status = request.form.get("status","")
    if new_status in ("Processing","Shipped","Delivered","Cancelled"):
        update_order_status(order_id, new_status, session["user"]["username"])
        flash(f"Status pesanan {order_id} → {new_status}","success")
    return redirect(url_for("seller_orders"))

@app.route("/seller/search")
@role_required("seller")
def seller_search():
    """API endpoint untuk search produk milik seller sendiri."""
    q  = request.args.get("q", "").strip()
    u  = session["user"]
    seller_username = u["username"]
    conn = get_conn()
    rows = conn.execute("""
        SELECT p.product_id, p.product_name, p.price_idr, p.discount_idr,
               p.stock, p.image_url, k.nama_kategori
        FROM produk p
        LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
        WHERE p.seller_id = ?
          AND (? = '' OR LOWER(p.product_name) LIKE ?)
        ORDER BY p.product_name
        LIMIT 20
    """, (seller_username, q, f"%{q.lower()}%")).fetchall()
    conn.close()
    products = []
    for r in rows:
        d = dict(r)
        d["category"] = d.pop("nama_kategori", "") or ""
        products.append(d)
    return jsonify({"products": products})

@app.route("/seller/products/add", methods=["GET","POST"])
@role_required("seller")
def seller_add_product():
    u = session["user"]
    categories = list(KATEGORI_MAP.values())
    if request.method == "POST":
        name = request.form.get("name","").strip()
        if not name:
            flash("Nama produk wajib diisi.","warning")
            return redirect(url_for("seller_add_product"))
        cat    = request.form.get("category","")
        subcat = request.form.get("subcategory","")
        pid = add_product(u["username"], u["name"], u.get("province",""), {
            "name":name,"category":cat,"subcategory":subcat,
            "price":request.form.get("price",0),
            "discount":request.form.get("discount",0),
            "stock":request.form.get("stock",0),
            "description":request.form.get("description",""),
        })
        # Simpan gambar produk jika diupload (add_product.html pakai name="photo")
        file = request.files.get("photo") or request.files.get("image")
        if file and file.filename:
            img_data = base64.b64encode(file.read()).decode()
            mime = file.content_type or "image/jpeg"
            img_url = f"data:{mime};base64,{img_data}"
            conn2 = get_conn()
            conn2.execute("UPDATE produk SET image_url=? WHERE product_id=?", (img_url, pid))
            conn2.commit(); conn2.close()
        add_notification(u["username"],"Produk Berhasil Ditambahkan!",
            f"'{name}' (ID:{pid}) sudah live.","info","fa-box","sage","/seller")
        flash(f"Produk '{name}' berhasil ditambahkan (ID: {pid}).","success")
        return redirect(url_for("seller_dashboard"))
    return render_template("seller/add_product.html",
        categories=categories, subcategories=SUBCATEGORIES)

@app.route("/seller/products/edit/<product_id>", methods=["GET","POST"])
@role_required("seller")
def seller_edit_product(product_id):
    u = session["user"]
    conn = get_conn()
    # JOIN dengan sub_kategori dan kategori supaya nama kategori tersedia di template
    row = conn.execute("""
        SELECT p.*, s.nama_subkategori, k.nama_kategori
        FROM produk p
        LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
        WHERE p.product_id=?
    """, (product_id,)).fetchone()
    conn.close()
    if not row: abort(404)
    p = dict(row)
    # Pastikan field category terisi dari nama_kategori jika belum ada
    if not p.get("category"):
        p["category"] = p.get("nama_kategori", "")
    if request.method == "POST":
        update_product_db(product_id, u["username"], {
            "name":        request.form.get("name", p["product_name"]),
            "category":    request.form.get("category", ""),
            "subcategory": request.form.get("subcategory", ""),
            "price":       request.form.get("price", p["price_idr"]),
            "discount":    request.form.get("discount", p.get("discount_idr", 0)),
            "stock":       request.form.get("stock", p["stock"]),
            "description": request.form.get("description", ""),
        })
        # Simpan gambar baru jika diupload
        file = request.files.get("image")
        if file and file.filename:
            img_data = base64.b64encode(file.read()).decode()
            mime = file.content_type or "image/jpeg"
            img_url = f"data:{mime};base64,{img_data}"
            conn2 = get_conn()
            conn2.execute("UPDATE produk SET image_url=? WHERE product_id=? AND seller_id=?",
                          (img_url, product_id, u["username"]))
            conn2.commit(); conn2.close()
        flash("Produk berhasil diperbarui.", "success")
        return redirect(url_for("seller_dashboard"))
    return render_template("seller/edit_product.html",
        product=p, categories=list(KATEGORI_MAP.values()),
        subcategories=SUBCATEGORIES)

@app.route("/seller/products/delete/<product_id>", methods=["POST"])
@app.route("/seller/delete/<product_id>", methods=["POST"])
@role_required("seller")
def seller_delete_product(product_id):
    delete_product_db(product_id, session["user"]["username"])
    flash("Produk berhasil dihapus.","danger")
    return redirect(url_for("seller_dashboard"))

@app.route("/seller/products/stock", methods=["POST"])
@role_required("seller")
def seller_update_stock():
    data  = request.json or {}
    pid   = data.get("product_id","")
    stock = int(data.get("stock",0))
    update_stock_db(pid, session["user"]["username"], stock)
    return jsonify({"ok":True,"new_stock":stock})

@app.route("/seller/reviews")
@role_required("seller")
def seller_reviews():
    u = session["user"]
    conn = get_conn()
    # Get reviews from orders by this seller
    reviews = conn.execute("""
        SELECT * FROM orders WHERE seller_username=? AND rating > 0
        ORDER BY order_date DESC
    """, (u["username"],)).fetchall()
    # Also get rekomendasi scores for this seller's products
    db_prods = get_seller_products(u["username"])
    prod_ids = [p["product_id"] for p in db_prods]
    avg_rating = 4.3
    if prod_ids:
        ph = ','.join('?' for _ in prod_ids)
        avg = conn.execute(f"SELECT AVG(user_rating) FROM rekomendasi WHERE product_id IN ({ph})",
                           prod_ids).fetchone()[0]
        avg_rating = round(float(avg or 4.3) * 5, 1)
    conn.close()
    return render_template("seller/reviews.html",
        reviews=[dict(r) for r in reviews],
        avg_rating=avg_rating,
        rating_counts={5:10,4:8,3:3,2:1,1:0},
        total_reviews=len(reviews))

@app.route("/seller/chat")
@role_required("seller")
def seller_chat():
    u     = session["user"]
    buyer = request.args.get("with","")
    msgs  = get_conversation(buyer, u["username"]) if buyer else []
    messages = [{"from":m["from_user"],"to":m["to_user"],"name":m["from_name"],
                 "text":m["message"],"ts":m["created_at"][-5:]} for m in msgs]
    return render_template("seller/chat.html",
        messages=messages, partner=buyer, partner_name=buyer or "")

# ─────────────────────────────────────────────────────────────────────────────
#  ADMIN
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/admin")
@role_required("admin")
def admin_dashboard():
    kpi    = get_kpi()
    conn   = get_conn()
    # Category distribution from rekomendasi
    cat_stats = conn.execute("""
        SELECT k.nama_kategori, COUNT(r.id_rekomendasi) as count,
               AVG(r.purchase_probability) as avg_pp
        FROM rekomendasi r
        JOIN produk p ON r.product_id = p.product_id
        JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        JOIN kategori k ON s.id_kategori = k.id_kategori
        GROUP BY k.nama_kategori
        ORDER BY count DESC
    """).fetchall()
    top_sellers = conn.execute("""
        SELECT seller_name, seller_province, COUNT(*) as products,
               AVG(product_price) as avg_price
        FROM produk WHERE seller_name != ''
        GROUP BY seller_name ORDER BY products DESC LIMIT 5
    """).fetchall()
    recent_orders = get_all_orders_db()[:10]
    notifs = get_notifications("admin", 8)
    unread = get_unread_notification_count("admin")
    # monthly data — simulate from rekomendasi
    monthly_labels = json.dumps(["Jan","Feb","Mar","Apr","Mei","Jun"])
    monthly_values = json.dumps([45,67,89,120,98,145])
    conn.close()
    # Status distribution for charts
    status_dist = [
        {"status":"Processing","count":15},
        {"status":"Shipped","count":28},
        {"status":"Delivered","count":87},
        {"status":"Cancelled","count":5},
    ]
    return render_template("admin/dashboard.html",
        kpi=kpi, cat_stats=[dict(r) for r in cat_stats],
        top_sellers=[dict(r) for r in top_sellers],
        recent_orders=recent_orders,
        m_labels=monthly_labels, m_values=monthly_values,
        status_dist=status_dist,
        notifs=notifs, unread=unread)

@app.route("/admin/landing-monitor")
@role_required("admin")
def admin_landing_monitor():
    kpi  = get_kpi()
    cats = list(KATEGORI_MAP.values())
    return render_template("admin/landing_monitor.html", kpi=kpi, categories=cats)

@app.route("/admin/users")
@role_required("admin")
def admin_users():
    conn = get_conn()
    users = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
    ua    = conn.execute("SELECT * FROM user_account LIMIT 20").fetchall()
    conn.close()
    sf = request.args.get("status","")
    return render_template("admin/users.html",
        users=[dict(u) for u in users],
        user_accounts=[dict(u) for u in ua],
        status_filter=sf)

@app.route("/admin/users/action", methods=["POST"])
@role_required("admin")
def admin_user_action():
    flash("Aksi pengguna berhasil.","success")
    return redirect(url_for("admin_users"))

@app.route("/admin/search")
@role_required("admin")
def admin_search():
    q = request.args.get("q","").strip()
    if not q:
        return jsonify({"products":[],"users":[]})
    conn = get_conn()
    # Search produk
    prods = conn.execute("""
        SELECT p.product_id, p.product_name, p.price_idr, p.image_url,
               p.seller_name, k.nama_kategori as category
        FROM produk p
        LEFT JOIN sub_kategori s ON p.id_subkategori=s.id_subkategori
        LEFT JOIN kategori k ON s.id_kategori=k.id_kategori
        WHERE LOWER(p.product_name) LIKE ? OR LOWER(p.brand) LIKE ? OR LOWER(p.seller_name) LIKE ?
        LIMIT 5
    """, (f"%{q.lower()}%",f"%{q.lower()}%",f"%{q.lower()}%")).fetchall()
    # Search user
    users = conn.execute("""
        SELECT username, name, email, role FROM users
        WHERE LOWER(name) LIKE ? OR LOWER(username) LIKE ? OR LOWER(email) LIKE ?
        LIMIT 4
    """, (f"%{q.lower()}%",f"%{q.lower()}%",f"%{q.lower()}%")).fetchall()
    conn.close()
    return jsonify({
        "products": [dict(p) for p in prods],
        "users":    [dict(u) for u in users],
    })

@app.route("/admin/sellers")
@role_required("admin")
def admin_sellers():
    sf = request.args.get("status", "")
    conn = get_conn()
    rows = conn.execute("""
        SELECT u.username, u.name, u.province, u.status, u.created_at,
               COUNT(p.product_id) as products
        FROM users u
        LEFT JOIN produk p ON p.seller_id = u.username
        WHERE u.role = 'seller'
        GROUP BY u.username
        ORDER BY u.created_at DESC
    """).fetchall()
    conn.close()
    sellers_raw = [dict(r) for r in rows]
    # Normalize to template-expected keys and map status
    sellers = []
    for s in sellers_raw:
        db_status = s.get("status", "active")
        # Map DB status → display status
        if db_status == "active":
            disp_status = "verified"
        elif db_status in ("pending", "suspended"):
            disp_status = db_status
        else:
            disp_status = "pending"
        sellers.append({
            "id":       s["username"],
            "name":     s["name"],
            "owner":    s["name"],
            "province": s.get("province", "-"),
            "category": "-",
            "status":   disp_status,
            "joined":   s.get("created_at", ""),
            "products": s.get("products", 0),
        })
    if sf:
        sellers = [s for s in sellers if s["status"] == sf]
    counts = {
        "all":      len(sellers_raw),
        "verified": sum(1 for s in sellers_raw if s.get("status","active")=="active"),
        "pending":  sum(1 for s in sellers_raw if s.get("status","")=="pending"),
        "rejected": sum(1 for s in sellers_raw if s.get("status","")=="rejected"),
    }
    return render_template("admin/sellers.html",
        sellers=sellers, status_filter=sf, counts=counts)

@app.route("/admin/sellers/action", methods=["POST"])
@role_required("admin")
def admin_seller_action():
    flash("Aksi penjual berhasil.","success")
    return redirect(url_for("admin_sellers"))

@app.route("/admin/orders")
@role_required("admin")
def admin_orders():
    sf = request.args.get("status","")
    q  = request.args.get("q","")
    orders = get_all_orders_db()
    if sf: orders = [o for o in orders if o.get("status")==sf]
    if q:  orders = [o for o in orders if q.lower() in o.get("product_name","").lower()]
    return render_template("admin/orders.html",
        orders=orders, statuses=["Processing","Shipped","Delivered","Cancelled"],
        status_filter=sf, q=q)

@app.route("/admin/orders/delete/<order_id>", methods=["POST"])
@role_required("admin")
def admin_order_delete(order_id):
    flash(f"Pesanan {order_id} dihapus.","danger")
    return redirect(url_for("admin_orders"))

@app.route("/admin/products")
@role_required("admin")
def admin_products():
    q   = request.args.get("q","").strip().lower()
    cat = request.args.get("category","")
    conn= get_conn()
    sql = """
        SELECT p.product_id, p.product_name, p.brand,
               p.price_idr, p.discount_idr, p.stock,
               p.seller_name, p.seller_province,
               s.nama_subkategori, k.nama_kategori
        FROM produk p
        JOIN sub_kategori s ON p.id_subkategori=s.id_subkategori
        JOIN kategori k ON s.id_kategori=k.id_kategori
        WHERE p.product_name != ''
    """
    params=[]
    if q:
        sql += " AND (p.product_name LIKE ? OR p.brand LIKE ?)"
        params.extend([f"%{q}%",f"%{q}%"])
    if cat:
        sql += " AND k.nama_kategori = ?"
        params.append(LUNA_TO_DB_CAT.get(cat,cat))
    sql += " ORDER BY p.product_id LIMIT 100"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    prods = [dict(r) for r in rows]
    for p in prods:
        p["category"]  = p.get("nama_kategori","")
        p["net_price"] = p["price_idr"] - p.get("discount_idr",0)
    return render_template("admin/products.html",
        products=prods, categories=list(KATEGORI_MAP.values()), q=q, category=cat)

@app.route("/admin/analytics")
@role_required("admin")
def admin_analytics():
    conn = get_conn()
    
    # Data Pendapatan per Provinsi
    prov_data = conn.execute("""
        SELECT seller_province as province, 
               COUNT(*) as products,
               SUM(price_idr) as revenue
        FROM produk 
        WHERE seller_province != ''
        GROUP BY seller_province 
        ORDER BY revenue DESC LIMIT 6
    """).fetchall()
    
    # Jika kosong, isi dummy
    if not prov_data:
        prov_data = [
            {"province": "DKI Jakarta", "revenue": 245000000},
            {"province": "Jawa Barat", "revenue": 168000000},
            {"province": "Jawa Tengah", "revenue": 124000000},
            {"province": "DI Yogyakarta", "revenue": 98000000},
            {"province": "Jawa Timur", "revenue": 85000000},
            {"province": "Banten", "revenue": 67000000},
        ]
    
    prov_labels = [row["province"] for row in prov_data]
    prov_values = [row["revenue"] for row in prov_data]

    # Data Performa Kurir (Dummy + Real jika ada)
    courier_perf = [
        {"courier": "JNE Regular", "deliveries": 1248, "avg_rating": 4.8, "revenue": 45600000},
        {"courier": "SiCepat Reguler", "deliveries": 987, "avg_rating": 4.6, "revenue": 38200000},
        {"courier": "J&T Express", "deliveries": 765, "avg_rating": 4.5, "revenue": 29800000},
        {"courier": "Pos Indonesia", "deliveries": 543, "avg_rating": 4.3, "revenue": 18700000},
    ]

    conn.close()

    return render_template("admin/analytics.html",
        prov_labels=prov_labels,
        prov_values=prov_values,
        courier_perf=courier_perf,
        kpi=get_kpi(),
        cat_data=[]  # kosongkan dulu
    )

@app.route("/admin/settings", methods=["GET","POST"])
@role_required("admin")
def admin_settings():
    if request.method=="POST":
        flash("Pengaturan berhasil disimpan.","success")
        return redirect(url_for("admin_settings"))
    settings={"site_name":"LUNA Platform","max_file_mb":10,"session_hours":24,
               "maintenance":False,"allow_register":True,"smtp_host":"smtp.gmail.com"}
    return render_template("admin/settings.html", settings=settings)

@app.route("/admin/profile", methods=["GET","POST"])
@role_required("admin")
def admin_profile():
    u      = session["user"]
    avatar = get_avatar(u["username"])
    if request.method=="POST":
        action = request.form.get("action","update")
        if action=="upload_avatar":
            file = request.files.get("avatar")
            if file and file.filename:
                data = base64.b64encode(file.read()).decode()
                mime = file.content_type or "image/jpeg"
                avatar = f"data:{mime};base64,{data}"
                save_avatar(u["username"], avatar)
                flash("Foto profil berhasil diperbarui.","success")
        else:
            u["name"]  = request.form.get("name",u["name"])
            u["email"] = request.form.get("email",u["email"])
            session["user"]=u; session.modified=True
            update_user_profile(u["username"],u["name"],u["email"],u.get("province",""))
            flash("Profil admin diperbarui.","success")
        return redirect(url_for("admin_profile"))
    return render_template("admin/profile.html", user=u, avatar=avatar)

# ─────────────────────────────────────────────────────────────────────────────
#  ADMIN — MODEL AI TRACKER (NEW)
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/admin/model-ai", methods=["GET", "POST"])
@role_required("admin")
def admin_model_ai():
    conn = get_conn()

    # ── Statistik overview model ──
    total_rek = conn.execute("SELECT COUNT(*) FROM rekomendasi").fetchone()[0]
    avg_pp    = conn.execute("SELECT AVG(purchase_probability) FROM rekomendasi").fetchone()[0] or 0
    avg_gs    = conn.execute("SELECT AVG(graph_similarity_score) FROM rekomendasi").fetchone()[0] or 0
    avg_pf    = conn.execute("SELECT AVG(personalization_factor) FROM rekomendasi").fetchone()[0] or 0
    clusters  = conn.execute("SELECT federated_cluster_id, COUNT(*) as c FROM rekomendasi GROUP BY federated_cluster_id ORDER BY c DESC LIMIT 6").fetchall()
    top_prods = conn.execute("""
        SELECT p.product_name, k.nama_kategori, AVG(r.purchase_probability) as avg_pp, COUNT(*) as hits
        FROM rekomendasi r
        JOIN produk p ON r.product_id = p.product_id
        LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
        GROUP BY r.product_id ORDER BY avg_pp DESC LIMIT 8
    """).fetchall()
    dist = conn.execute("""
        SELECT
          SUM(CASE WHEN purchase_probability >= 0.7 THEN 1 ELSE 0 END) as high,
          SUM(CASE WHEN purchase_probability >= 0.4 AND purchase_probability < 0.7 THEN 1 ELSE 0 END) as med,
          SUM(CASE WHEN purchase_probability < 0.4 THEN 1 ELSE 0 END) as low
        FROM rekomendasi
    """).fetchone()

    stats = {
        "total_rek": total_rek,
        "avg_pp":    round(avg_pp * 100, 1),
        "avg_gs":    round(avg_gs * 100, 1),
        "avg_pf":    round(avg_pf * 100, 1),
        "clusters":  [dict(c) for c in clusters],
        "top_prods": [dict(p) for p in top_prods],
        "dist":      dict(dist) if dist else {"high":0,"med":0,"low":0},
    }

    result = None
    if request.method == "POST":
        user_id    = request.form.get("user_id","").strip().upper()
        product_id = request.form.get("product_id","").strip().upper()
        if user_id and product_id:
            rek = conn.execute("""
                SELECT * FROM rekomendasi
                WHERE user_id=? AND product_id=?
                ORDER BY id_rekomendasi DESC LIMIT 1
            """, (user_id, product_id)).fetchone()
            prod = conn.execute("""
                SELECT p.*, k.nama_kategori, s.nama_subkategori
                FROM produk p
                LEFT JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
                LEFT JOIN kategori k ON s.id_kategori = k.id_kategori
                WHERE p.product_id=?
            """, (product_id,)).fetchone()
            result = {
                "user_id":    user_id,
                "product_id": product_id,
                "rek":        dict(rek) if rek else None,
                "product":    dict(prod) if prod else None,
            }

    conn.close()
    return render_template("admin/model_ai.html", result=result, stats=stats)

# ── Error handlers ────────────────────────────────────────────────────────────
@app.errorhandler(403)
def forbidden(e):   return render_template("errors/403.html"), 403
@app.errorhandler(404)
def not_found(e):   return render_template("errors/404.html"), 404
@app.errorhandler(500)
def server_error(e):return render_template("errors/500.html"), 500

if __name__=="__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
