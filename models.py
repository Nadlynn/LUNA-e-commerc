"""
LUNA — SQLAlchemy Models (mirrors indonesiadb schema)
"""
from datetime import datetime
from app import db


class User(db.Model):
    __tablename__ = "users"
    id         = db.Column(db.Integer, primary_key=True)
    username   = db.Column(db.String(50), unique=True, nullable=False)
    email      = db.Column(db.String(120), unique=True, nullable=False)
    password   = db.Column(db.String(255), nullable=False)  # bcrypt in prod
    role       = db.Column(db.Enum("admin","seller","customer"), default="customer")
    full_name  = db.Column(db.String(100))
    avatar_url = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    orders   = db.relationship("Order",    back_populates="buyer",  lazy="dynamic")
    wishlist = db.relationship("Wishlist", back_populates="user",   lazy="dynamic")


class Seller(db.Model):
    __tablename__ = "sellers"
    id        = db.Column(db.String(10), primary_key=True)   # SEL-xx
    name      = db.Column(db.String(100), nullable=False)
    province  = db.Column(db.String(100))
    user_id   = db.Column(db.Integer, db.ForeignKey("users.id"))
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)

    products = db.relationship("Product", back_populates="seller", lazy="dynamic")


class Category(db.Model):
    __tablename__ = "categories"
    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)

    products = db.relationship("Product", back_populates="category_rel", lazy="dynamic")


class Product(db.Model):
    __tablename__ = "products"
    id          = db.Column(db.String(10), primary_key=True)  # PRD-xxx
    name        = db.Column(db.String(200), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"))
    seller_id   = db.Column(db.String(10), db.ForeignKey("sellers.id"))
    price       = db.Column(db.BigInteger, nullable=False)
    discount    = db.Column(db.BigInteger, default=0)
    stock       = db.Column(db.Integer, default=0)
    image_url   = db.Column(db.String(255))
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    seller       = db.relationship("Seller",   back_populates="products")
    category_rel = db.relationship("Category", back_populates="products")
    order_items  = db.relationship("OrderItem", back_populates="product", lazy="dynamic")
    wishlists    = db.relationship("Wishlist",  back_populates="product", lazy="dynamic")


class Order(db.Model):
    __tablename__ = "orders"
    id             = db.Column(db.String(10), primary_key=True)  # ORD-xxx
    buyer_id       = db.Column(db.Integer, db.ForeignKey("users.id"))
    buyer_province = db.Column(db.String(100))
    courier        = db.Column(db.String(50))
    shipping_cost  = db.Column(db.Integer, default=0)
    status         = db.Column(db.Enum("Processing","Shipped","Delivered","Cancelled"), default="Processing")
    rating         = db.Column(db.SmallInteger)
    review         = db.Column(db.Text)
    order_date     = db.Column(db.Date)
    shipped_date   = db.Column(db.Date)
    delivered_date = db.Column(db.Date)

    buyer = db.relationship("User",      back_populates="orders")
    items = db.relationship("OrderItem", back_populates="order",  lazy="dynamic")
    logs  = db.relationship("ShipmentLog", back_populates="order", lazy="dynamic")


class OrderItem(db.Model):
    __tablename__ = "order_items"
    id         = db.Column(db.Integer, primary_key=True)
    order_id   = db.Column(db.String(10), db.ForeignKey("orders.id"))
    product_id = db.Column(db.String(10), db.ForeignKey("products.id"))
    quantity   = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.BigInteger, nullable=False)
    discount   = db.Column(db.BigInteger, default=0)

    order   = db.relationship("Order",   back_populates="items")
    product = db.relationship("Product", back_populates="order_items")


class Wishlist(db.Model):
    __tablename__ = "wishlist"
    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey("users.id"))
    product_id = db.Column(db.String(10), db.ForeignKey("products.id"))
    added_at   = db.Column(db.DateTime, default=datetime.utcnow)

    user    = db.relationship("User",    back_populates="wishlist")
    product = db.relationship("Product", back_populates="wishlists")


class ShipmentLog(db.Model):
    __tablename__ = "shipment_logs"
    id          = db.Column(db.Integer, primary_key=True)
    order_id    = db.Column(db.String(10), db.ForeignKey("orders.id"))
    location    = db.Column(db.String(200))
    description = db.Column(db.Text)
    logged_at   = db.Column(db.DateTime, default=datetime.utcnow)

    order = db.relationship("Order", back_populates="logs")
