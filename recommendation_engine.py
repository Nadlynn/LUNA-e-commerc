"""
LUNA Recommendation Engine v2.0
Uses pre-trained models from Data Science team:
  - model/tfidf_model.pkl        : TfidfVectorizer (vocab=58)
  - model/cosine_similarity.pkl  : Content-Based matrix (1000×1000)
  - model/user_similarity.pkl    : Collaborative matrix (285×285)

Algorithm:
  1. Content-Based  : cosine_similarity[rek_idx] → produk mirip
  2. Collaborative  : user_similarity[user_idx]  → user serupa → produk mereka
  3. Hybrid         : Score = α×Content + (1-α)×Collab, α=0.7
  4. Ranking        : Sort by purchase_probability DESC
  5. Classify       : PP ≥ 0.5 = Rekomendasi Utama, < 0.5 = Hasil Filter
"""

import os, pickle, sqlite3, numpy as np
from sklearn.metrics.pairwise import cosine_similarity as sk_cosine

BASE_DIR   = os.path.dirname(__file__)
MODEL_DIR  = os.path.join(BASE_DIR, "model")
DB_PATH    = os.path.join(BASE_DIR, "luna.db")

# ── Singleton cache ────────────────────────────────────────────────────────────
_CACHE = {
    "loaded":          False,
    "tfidf":           None,   # TfidfVectorizer
    "cos_sim":         None,   # ndarray (1000,1000) — rekomendasi row similarity
    "user_sim":        None,   # ndarray (285,285)   — user similarity
    "rek_list":        None,   # list of (user_id, product_id) ordered by id_rekomendasi
    "user_ids":        None,   # list of user_id ordered by user_account
    "product_ids":     None,   # list of unique product_id from rekomendasi
}

def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def _load_models():
    """Load pkl files + build index maps from DB."""
    global _CACHE
    if _CACHE["loaded"]:
        return

    # Load pkl files
    with open(os.path.join(MODEL_DIR, "tfidf_model.pkl"), "rb") as f:
        _CACHE["tfidf"] = pickle.load(f)
    with open(os.path.join(MODEL_DIR, "cosine_similarity.pkl"), "rb") as f:
        _CACHE["cos_sim"] = pickle.load(f)  # shape (1000,1000)
    with open(os.path.join(MODEL_DIR, "user_similarity.pkl"), "rb") as f:
        _CACHE["user_sim"] = pickle.load(f)  # shape (285,285)

    conn = _get_conn()

    # Build rekomendasi index: row i in cos_sim → (user_id, product_id)
    # IMPORTANT: cos_sim matrix is 1000x1000, only use first 1000 rows
    reks = conn.execute(
        "SELECT user_id, product_id FROM rekomendasi ORDER BY id_rekomendasi LIMIT 1000"
    ).fetchall()
    _CACHE["rek_list"] = [(r["user_id"], r["product_id"]) for r in reks]

    # Build user index: row i in user_sim → user_id
    users = conn.execute(
        "SELECT user_id FROM user_account ORDER BY user_id"
    ).fetchall()
    _CACHE["user_ids"] = [u["user_id"] for u in users]

    # Unique product list from rekomendasi
    prods = conn.execute(
        "SELECT DISTINCT product_id FROM rekomendasi ORDER BY product_id"
    ).fetchall()
    _CACHE["product_ids"] = [p["product_id"] for p in prods]

    conn.close()
    _CACHE["loaded"] = True


def _get_product_info(product_ids: list) -> dict:
    """Fetch product details from DB. Returns {product_id: dict}."""
    if not product_ids:
        return {}
    conn = _get_conn()
    ph   = ",".join("?" for _ in product_ids)
    rows = conn.execute(f"""
        SELECT p.product_id, p.product_name, p.brand,
               p.price_idr, p.discount_idr, p.seller_name, p.seller_province,
               p.image_url,
               s.nama_subkategori, k.nama_kategori,
               AVG(r.purchase_probability)    AS avg_pp,
               AVG(r.graph_similarity_score)  AS avg_gs,
               r.federated_cluster_id         AS fed_id,
               AVG(r.local_model_accuracy)    AS avg_la,
               AVG(r.global_model_weight)     AS avg_gw,
               AVG(r.personalization_factor)  AS avg_pf
        FROM produk p
        JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        JOIN kategori k     ON s.id_kategori    = k.id_kategori
        LEFT JOIN rekomendasi r ON p.product_id = r.product_id
        WHERE p.product_id IN ({ph})
        GROUP BY p.product_id
    """, product_ids).fetchall()
    conn.close()

    result = {}
    for row in rows:
        d = dict(row)
        d["category"]    = d.get("nama_kategori", "")
        d["subcategory"] = d.get("nama_subkategori", "")
        d["net_price"]   = (d.get("price_idr") or 0) - (d.get("discount_idr") or 0)
        d["discount"]    = d.get("discount_idr") or 0
        d["price"]       = d.get("price_idr") or 0
        d["avg_rating"]  = round(float(d.get("avg_pp") or 0) * 5, 1)
        d["total_sold"]  = 0
        result[d["product_id"]] = d
    return result


def _build_result(product_id, prod_info, hybrid_score, content_score, collab_score):
    """Build standardized result dict."""
    p   = prod_info.get(product_id, {})
    avg_pp = float(p.get("avg_pp") or 0)
    return {
        "product_id":             product_id,
        "product_name":           p.get("product_name") or "",
        "category":               p.get("category") or "",
        "subcategory":            p.get("subcategory") or "",
        "brand":                  p.get("brand") or "",
        "net_price":              p.get("net_price") or 0,
        "price_idr":              p.get("price_idr") or 0,
        "discount_idr":           p.get("discount_idr") or 0,
        "discount":               p.get("discount") or 0,
        "price":                  p.get("price") or 0,
        "avg_rating":             p.get("avg_rating") or 0,
        "total_sold":             0,
        "seller_name":            p.get("seller_name") or "",
        "seller_province":        p.get("seller_province") or "",
        "image_url":              p.get("image_url") or None,
        # ML scores
        "hybrid_score":           round(float(hybrid_score), 6),
        "content_score":          round(float(content_score), 6),
        "collab_score":           round(float(collab_score), 6),
        "purchase_probability":   round(avg_pp * 100, 1),
        "purchase_probability_pct": round(avg_pp * 100, 1),
        "graph_similarity_score": round(float(p.get("avg_gs") or 0), 6),
        "federated_cluster_id":   str(p.get("fed_id") or "0"),
        "local_model_accuracy":   round(float(p.get("avg_la") or 0), 6),
        "global_model_weight":    round(float(p.get("avg_gw") or 0), 6),
        "personalization_factor": round(float(p.get("avg_pf") or 0), 6),
        # Classification — sesuai flowchart: PP ≥ 0.5 = Rekomendasi Utama
        "is_primary_rec":         avg_pp >= 0.5,
        "badge":                  "REKOMENDASI UTAMA" if avg_pp >= 0.5 else "HASIL FILTER",
        "recommended":            1 if avg_pp >= 0.5 else 0,
    }


# ── CORE: Hybrid Recommendation ───────────────────────────────────────────────
def hybrid_recommend(product_id: str, user_id: str = None,
                     top_n: int = 10, alpha: float = 0.7) -> list:
    """
    Hybrid recommendation using pre-trained pkl models.

    Steps:
    1. Content-Based : find rows in cos_sim where product_id matches → avg similarity
    2. Collaborative : find user in user_sim → similar users → their products
    3. Hybrid        : α×content + (1-α)×collab
    4. Sort by hybrid score DESC, return top_n
    """
    _load_models()
    cos_sim  = _CACHE["cos_sim"]    # (1000,1000)
    user_sim = _CACHE["user_sim"]   # (285,285)
    rek_list = _CACHE["rek_list"]   # [(user_id, product_id), ...]
    user_ids = _CACHE["user_ids"]   # [U0001, U0002, ...]

    # ── Step 1: Content-Based via cosine_similarity.pkl ───────────────────────
    # Find all rekomendasi rows for this product
    prod_indices = [i for i, (_, pid) in enumerate(rek_list) if pid == product_id and i < len(cos_sim)]

    if not prod_indices:
        return _fallback_popular(top_n)

    # Average similarity across all rows for this product
    # cos_sim shape: (1000,1000) — row i is similarity of rek[i] to all others
    content_scores_raw = np.mean(cos_sim[prod_indices], axis=0)  # shape (1000,)

    # Aggregate by product: max content score per product
    product_content: dict = {}
    for i, (_, pid) in enumerate(rek_list):
        if pid == product_id:
            continue
        score = float(content_scores_raw[i])
        if pid not in product_content or score > product_content[pid]:
            product_content[pid] = score

    # ── Step 2: Collaborative via user_similarity.pkl ─────────────────────────
    product_collab: dict = {}

    if user_id and user_id.upper() in user_ids:
        u_idx = user_ids.index(user_id.upper())
        # Get top-20 similar users
        user_scores = user_sim[u_idx]                    # shape (285,)
        similar_u_indices = np.argsort(user_scores)[::-1][1:21]  # top 20, skip self

        for u_i in similar_u_indices:
            sim_score = float(user_scores[u_i])
            if sim_score <= 0:
                continue
            sim_user_id = user_ids[u_i]
            # Products this similar user interacted with
            for _, (uid, pid) in enumerate(rek_list):
                if uid == sim_user_id and pid != product_id:
                    if pid not in product_collab or sim_score > product_collab[pid]:
                        product_collab[pid] = sim_score

    # ── Step 3: Array Padding + Hybrid ────────────────────────────────────────
    all_pids = list(set(list(product_content.keys()) + list(product_collab.keys())))

    scored = []
    for pid in all_pids:
        c_score = product_content.get(pid, 0.0)
        u_score = product_collab.get(pid, 0.0)
        # Hybrid: α=0.7 Content + 0.3 Collab (sesuai laporan)
        h_score = alpha * c_score + (1 - alpha) * u_score
        scored.append((pid, h_score, c_score, u_score))

    # Sort by hybrid score DESC
    scored.sort(key=lambda x: -x[1])
    top = scored[:top_n]

    # Fetch product info
    top_pids  = [x[0] for x in top]
    prod_info = _get_product_info(top_pids)

    results = []
    for pid, h_score, c_score, u_score in top:
        if pid in prod_info:
            results.append(_build_result(pid, prod_info, h_score, c_score, u_score))

    return results


# ── SEARCH with Recommendation (DAD Level 1: Proses 2.0 + 3.0) ───────────────
def search_with_recommendation(query: str = "", category: str = "",
                                subcategory: str = "", user_id: str = None,
                                user_province: str = "", top_n: int = 12) -> dict:
    """
    Proses 2.0: Query produk dari DB
    Proses 3.0: Score tiap produk dengan hybrid model
    Output: sorted by purchase_probability DESC
    """
    _load_models()
    conn = _get_conn()

    # ── Proses 2.0: Kueri & Filter ────────────────────────────────────────────
    sql    = """
        SELECT DISTINCT p.product_id, p.product_name, p.brand,
               p.price_idr, p.discount_idr, p.seller_name, p.seller_province,
               p.image_url,
               s.nama_subkategori, k.nama_kategori
        FROM produk p
        JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        JOIN kategori k     ON s.id_kategori    = k.id_kategori
        WHERE p.product_name != ''
    """
    params = []
    if query:
        sql += " AND (LOWER(p.product_name) LIKE ? OR LOWER(p.brand) LIKE ?)"
        params.extend([f"%{query.lower()}%", f"%{query.lower()}%"])
    if category:
        sql += " AND k.nama_kategori = ?"
        params.append(category)
    if subcategory:
        sql += " AND s.nama_subkategori = ?"
        params.append(subcategory)
    sql += " LIMIT 20"

    rows = conn.execute(sql, params).fetchall()
    conn.close()

    if not rows:
        return {"found": False,
                "message": f"Produk '{query}' tidak ditemukan.",
                "results": []}

    # ── Proses 3.0: Ranking Engine — score each found product ─────────────────
    cos_sim  = _CACHE["cos_sim"]
    user_sim = _CACHE["user_sim"]
    rek_list = _CACHE["rek_list"]
    user_ids = _CACHE["user_ids"]

    # Get user index for collaborative
    u_idx = None
    if user_id and user_id.upper() in user_ids:
        u_idx = user_ids.index(user_id.upper())

    results = []
    for row in rows:
        pid      = row["product_id"]
        category_name = row["nama_kategori"] or ""

        # Content score: average cosine similarity of this product's rek rows
        prod_rek_indices = [i for i, (_, p) in enumerate(rek_list) if p == pid]
        if prod_rek_indices:
            # Cap indices to pkl matrix size (1000)
            safe_indices = [i for i in prod_rek_indices if i < len(cos_sim)]
            if safe_indices:
                content_score = float(np.mean(
                    np.max(cos_sim[safe_indices], axis=0)
                ))
            else:
                content_score = 0.1
        else:
            content_score = 0.1

        # Collaborative score: similarity between user and users who liked this product
        collab_score = 0.0
        if u_idx is not None and prod_rek_indices:
            users_who_liked = list({rek_list[i][0] for i in prod_rek_indices})
            liked_indices   = [user_ids.index(u) for u in users_who_liked if u in user_ids]
            if liked_indices:
                collab_score = float(np.mean(user_sim[u_idx][liked_indices]))

        # Hybrid: α=0.7
        hybrid_score = 0.7 * content_score + 0.3 * collab_score

        # Get PP from DB
        conn2 = _get_conn()
        rek = conn2.execute("""
            SELECT AVG(purchase_probability) as pp,
                   AVG(graph_similarity_score) as gs,
                   federated_cluster_id as fc,
                   AVG(local_model_accuracy) as la,
                   AVG(global_model_weight) as gw,
                   AVG(personalization_factor) as pf
            FROM rekomendasi WHERE product_id=?
        """, (pid,)).fetchone()
        conn2.close()

        avg_pp = float(rek["pp"] or 0) if rek else 0.0
        is_primary = avg_pp >= 0.5

        net_price = (row["price_idr"] or 0) - (row["discount_idr"] or 0)

        results.append({
            "product_id":               pid,
            "product_name":             row["product_name"] or "",
            "category":                 category_name,
            "subcategory":              row["nama_subkategori"] or "",
            "brand":                    row["brand"] or "",
            "net_price":                net_price,
            "price_idr":                row["price_idr"] or 0,
            "discount_idr":             row["discount_idr"] or 0,
            "discount":                 row["discount_idr"] or 0,
            "price":                    row["price_idr"] or 0,
            "avg_rating":               round(avg_pp * 5, 1),
            "total_sold":               len(prod_rek_indices),
            "seller_name":              row["seller_name"] or "",
            "seller_province":          row["seller_province"] or "",
            "image_url":                row["image_url"] if "image_url" in row.keys() else None,
            # ML Scores dari pkl + DB
            "hybrid_score":             round(hybrid_score, 6),
            "content_score":            round(content_score, 6),
            "collab_score":             round(collab_score, 6),
            "purchase_probability":     round(avg_pp * 100, 1),
            "purchase_probability_pct": round(avg_pp * 100, 1),
            "graph_similarity_score":   round(float(rek["gs"] or 0) if rek else 0, 6),
            "federated_cluster_id":     str(rek["fc"] or "0") if rek else "0",
            "local_model_accuracy":     round(float(rek["la"] or 0) if rek else 0, 6),
            "global_model_weight":      round(float(rek["gw"] or 0) if rek else 0, 6),
            "personalization_factor":   round(float(rek["pf"] or 0) if rek else 0, 6),
            # Classification
            "is_primary_rec":           is_primary,
            "badge":                    "REKOMENDASI UTAMA" if is_primary else "HASIL FILTER",
            "recommended":              1 if is_primary else 0,
        })

    # Sort by purchase_probability DESC (Proses 3.0 sesuai laporan)
    results.sort(key=lambda x: x["purchase_probability"], reverse=True)

    return {"found": True, "results": results, "total": len(results)}


# ── HOME: get recommendations for landing page sections ───────────────────────
def get_user_subkategori(user_id: str) -> list:
    """Get top sub_kategori for a user based on their rekomendasi history."""
    if not user_id:
        return []
    conn = _get_conn()
    rows = conn.execute("""
        SELECT s.id_subkategori, s.nama_subkategori,
               COUNT(*) as freq,
               AVG(r.purchase_probability) as avg_pp
        FROM rekomendasi r
        JOIN produk p ON r.product_id = p.product_id
        JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
        WHERE r.user_id = ?
        GROUP BY s.id_subkategori
        ORDER BY avg_pp DESC, freq DESC
        LIMIT 5
    """, (user_id.upper(),)).fetchall()
    conn.close()
    return [{"id_subkategori": r["id_subkategori"],
             "nama_subkategori": r["nama_subkategori"],
             "avg_pp": float(r["avg_pp"] or 0)} for r in rows]


def get_home_recommendations(user_id: str = None, province: str = "",
                              section: str = "top_rated", limit: int = 6) -> list:
    """
    Get recommendations for home page sections.
    Personalized by user's sub_kategori history from rekomendasi table.
    """
    _load_models()
    conn = _get_conn()
    uid = user_id.upper() if user_id else None

    # Get user's top sub_kategori for personalization
    user_subcats = []
    if uid:
        sub_rows = conn.execute("""
            SELECT DISTINCT s.id_subkategori
            FROM rekomendasi r
            JOIN produk p ON r.product_id = p.product_id
            JOIN sub_kategori s ON p.id_subkategori = s.id_subkategori
            WHERE r.user_id = ?
            ORDER BY r.purchase_probability DESC LIMIT 5
        """, (uid,)).fetchall()
        user_subcats = [r["id_subkategori"] for r in sub_rows]

    if section == "top_rated":
        # Top PP products — personalized by user's sub_kategori if available
        if user_subcats:
            ph = ",".join("?" for _ in user_subcats)
            rows = conn.execute(f"""
                SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                FROM rekomendasi r
                JOIN produk p ON r.product_id = p.product_id
                WHERE p.product_name != '' AND r.recommended = 1
                  AND p.id_subkategori IN ({ph})
                GROUP BY p.product_id
                ORDER BY avg_pp DESC LIMIT ?
            """, user_subcats + [limit]).fetchall()
            # Pad with general top-rated if not enough
            if len(rows) < limit:
                rows2 = conn.execute("""
                    SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                    FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
                    WHERE p.product_name!='' AND r.recommended=1
                    GROUP BY p.product_id ORDER BY avg_pp DESC LIMIT ?
                """, (limit,)).fetchall()
                seen = {r["product_id"] for r in rows}
                rows = list(rows) + [r for r in rows2 if r["product_id"] not in seen]
                rows = rows[:limit]
        else:
            rows = conn.execute("""
                SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
                WHERE p.product_name!='' AND r.recommended=1
                GROUP BY p.product_id ORDER BY avg_pp DESC LIMIT ?
            """, (limit,)).fetchall()

    elif section == "near_you":
        # Products from same province + user's preferred sub_kategori
        prov_word = province.split()[0] if province else "Jakarta"
        if user_subcats:
            ph = ",".join("?" for _ in user_subcats)
            rows = conn.execute(f"""
                SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                FROM produk p
                JOIN rekomendasi r ON p.product_id = r.product_id
                WHERE p.seller_province LIKE ? AND p.product_name != ''
                  AND p.id_subkategori IN ({ph})
                GROUP BY p.product_id ORDER BY avg_pp DESC LIMIT ?
            """, [f"%{prov_word}%"] + user_subcats + [limit]).fetchall()
        else:
            rows = []
        if not rows:
            rows = conn.execute("""
                SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                FROM produk p JOIN rekomendasi r ON p.product_id=r.product_id
                WHERE p.seller_province LIKE ? AND p.product_name!=''
                GROUP BY p.product_id ORDER BY avg_pp DESC LIMIT ?
            """, (f"%{prov_word}%", limit)).fetchall()
        if not rows:
            rows = conn.execute("""
                SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
                WHERE p.product_name!='' GROUP BY p.product_id
                ORDER BY RANDOM() LIMIT ?
            """, (limit,)).fetchall()

    elif section == "collaborative":
        # Users with similar behavior (user_similarity.pkl) → their top sub_kategori products
        user_ids = _CACHE["user_ids"]
        user_sim = _CACHE["user_sim"]

        if uid and uid in user_ids:
            u_idx   = user_ids.index(uid)
            sim_arr = user_sim[u_idx]
            top_u   = np.argsort(sim_arr)[::-1][1:11]
            sim_uids = [user_ids[i] for i in top_u if sim_arr[i] > 0]

            if sim_uids:
                ph = ",".join("?" for _ in sim_uids)
                # Get sub_kategori preferred by similar users
                sim_subcats_rows = conn.execute(f"""
                    SELECT DISTINCT p.id_subkategori
                    FROM rekomendasi r
                    JOIN produk p ON r.product_id = p.product_id
                    WHERE r.user_id IN ({ph})
                    ORDER BY r.purchase_probability DESC LIMIT 5
                """, sim_uids).fetchall()
                sim_subcats = [r["id_subkategori"] for r in sim_subcats_rows]

                if sim_subcats:
                    ph2 = ",".join("?" for _ in sim_subcats)
                    rows = conn.execute(f"""
                        SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                        FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
                        WHERE p.id_subkategori IN ({ph2}) AND p.product_name!=''
                        GROUP BY p.product_id ORDER BY avg_pp DESC LIMIT ?
                    """, sim_subcats + [limit]).fetchall()
                else:
                    rows = conn.execute(f"""
                        SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                        FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
                        WHERE r.user_id IN ({ph}) AND p.product_name!=''
                        GROUP BY p.product_id ORDER BY avg_pp DESC LIMIT ?
                    """, sim_uids + [limit]).fetchall()
            else:
                rows = []
        else:
            rows = []

        if not rows:
            rows = conn.execute("""
                SELECT p.product_id, COUNT(DISTINCT r.user_id) as uc,
                       AVG(r.purchase_probability) as avg_pp
                FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
                WHERE p.product_name!=''
                GROUP BY p.product_id ORDER BY uc DESC LIMIT ?
            """, (limit,)).fetchall()

    elif section == "history":
        # Products from user's most interacted sub_kategori (personalized beranda)
        if uid and user_subcats:
            ph = ",".join("?" for _ in user_subcats)
            rows = conn.execute(f"""
                SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                FROM rekomendasi r
                JOIN produk p ON r.product_id = p.product_id
                WHERE p.id_subkategori IN ({ph}) AND p.product_name != ''
                  AND p.product_id NOT IN (
                      SELECT product_id FROM rekomendasi WHERE user_id=?
                  )
                GROUP BY p.product_id
                ORDER BY avg_pp DESC LIMIT ?
            """, user_subcats + [uid, limit]).fetchall()
            if not rows:
                rows = conn.execute(f"""
                    SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                    FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
                    WHERE p.id_subkategori IN ({ph}) AND p.product_name!=''
                    GROUP BY p.product_id ORDER BY avg_pp DESC LIMIT ?
                """, user_subcats + [limit]).fetchall()
        elif uid:
            rows = conn.execute("""
                SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
                WHERE r.user_id=? AND p.product_name!=''
                GROUP BY p.product_id ORDER BY avg_pp DESC LIMIT ?
            """, (uid, limit)).fetchall()
        else:
            rows = conn.execute("""
                SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
                FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
                WHERE p.product_name!='' GROUP BY p.product_id
                ORDER BY RANDOM() LIMIT ?
            """, (limit,)).fetchall()
    else:
        rows = []

    conn.close()
    if not rows:
        return []

    pids      = [r["product_id"] for r in rows]
    prod_info = _get_product_info(pids)
    results   = []
    for row in rows:
        pid    = row["product_id"]
        avg_pp = float(row["avg_pp"] or 0)
        if pid in prod_info:
            results.append({
                **_build_result(pid, prod_info, avg_pp, avg_pp * 0.7, avg_pp * 0.3),
                "purchase_probability_pct": round(avg_pp * 100, 1),
            })
    return results


def _fallback_popular(limit=10):
    conn = _get_conn()
    rows = conn.execute("""
        SELECT p.product_id, AVG(r.purchase_probability) as avg_pp
        FROM rekomendasi r JOIN produk p ON r.product_id=p.product_id
        WHERE p.product_name!='' AND r.recommended=1
        GROUP BY p.product_id ORDER BY avg_pp DESC LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    if not rows: return []
    pids      = [r["product_id"] for r in rows]
    prod_info = _get_product_info(pids)
    return [_build_result(pid, prod_info, float(row["avg_pp"] or 0),
                          float(row["avg_pp"] or 0) * 0.7,
                          float(row["avg_pp"] or 0) * 0.3)
            for row, pid in zip(rows, pids) if pid in prod_info]


def preload():
    """Call at app startup to warm cache."""
    _load_models()


# ── Save user interaction (update beranda setelah search) ─────────────────────
def save_user_interaction(username: str, product_id: str, action: str = "view"):
    """
    Track user interactions so beranda can update recommendations.
    Stores in user_sessions table.
    """
    try:
        conn = _get_conn()
        # Get latest session
        sess = conn.execute(
            "SELECT id, products_viewed FROM user_sessions WHERE username=? ORDER BY session_start DESC LIMIT 1",
            (username,)
        ).fetchone()
        import json
        if sess:
            viewed = json.loads(sess["products_viewed"] or "[]")
            if product_id not in viewed:
                viewed.append(product_id)
                conn.execute(
                    "UPDATE user_sessions SET products_viewed=?, pages_viewed=pages_viewed+1 WHERE id=?",
                    (json.dumps(viewed[-20:]), sess["id"])  # keep last 20
                )
        conn.commit()
        conn.close()
    except Exception:
        pass


def get_user_viewed_products(username: str) -> list:
    """Get products user recently viewed — for beranda personalization."""
    try:
        conn = _get_conn()
        sess = conn.execute(
            "SELECT products_viewed FROM user_sessions WHERE username=? ORDER BY session_start DESC LIMIT 1",
            (username,)
        ).fetchone()
        conn.close()
        if sess:
            import json
            return json.loads(sess["products_viewed"] or "[]")
    except Exception:
        pass
    return []
