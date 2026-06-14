# LUNA — Logistics Unit & Network Analytics

**Earth Tone Edition** — Flask MVC · Pandas · SQLAlchemy

## Quick Start

```bash
cd luna
python -m venv venv && source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # edit SECRET_KEY for production
python app.py                 # http://localhost:5000
```

## Demo Credentials

| Role     | Username | Password   |
|----------|----------|------------|
| Admin    | admin    | admin123   |
| Seller   | seller   | seller123  |
| Customer | user     | user123    |

## Folder Structure

```
luna/
├── app.py                    # Routes + Recommendation Engine
├── models.py                 # SQLAlchemy ORM (mirrors indonesiadb)
├── requirements.txt
├── .env.example
├── data/
│   └── dataset_final_gabungan.csv
├── static/
│   ├── css/style.css         # Earth Tone Design System
│   └── js/main.js            # Theme, search, wishlist, cart
└── templates/
    ├── base.html             # Master layout (sidebar + topbar + bottom nav)
    ├── auth/login.html
    ├── auth/signup.html
    ├── customer/home.html    # Recommendation feed
    ├── customer/products.html
    ├── customer/detail.html
    ├── customer/wishlist.html
    ├── customer/profile.html
    ├── admin/dashboard.html
    ├── admin/orders.html
    ├── admin/products.html
    ├── admin/sellers.html
    ├── admin/analytics.html
    ├── seller/dashboard.html
    ├── seller/orders.html
    ├── seller/add_product.html
    └── errors/{403,404,500}.html
```

## Recommendation Engine

Score = `0.4×rating + 0.3×popularity + 0.2×location_match + 0.1×discount`

All weights normalised 0–1 before scoring. Province match boosts local sellers.

## Production

```bash
# MySQL
export DATABASE_URL=mysql+pymysql://user:pass@host/indonesiadb
# Run
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```
"# LUNA-e-commerc" 
