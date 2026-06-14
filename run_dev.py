"""
Dev runner — patches optional deps so app runs without DB/Session packages.
In production: install all requirements.txt normally.
"""
import sys, types

# Stub flask_sqlalchemy
sqla_mod = types.ModuleType("flask_sqlalchemy")
class FakeSQLAlchemy:
    def __init__(self, app=None, **kw): pass
    def init_app(self, app): pass
    class Model: pass
    class Column: pass
    class Integer: pass
    class String: pass
    class Text: pass
    class BigInteger: pass
    class SmallInteger: pass
    class Date: pass
    class DateTime: pass
    class Enum: pass
    def ForeignKey(self, *a, **k): pass
    def relationship(self, *a, **k): return []
    class session:
        @staticmethod
        def commit(): pass
    def create_all(self): pass
sqla_mod.SQLAlchemy = FakeSQLAlchemy
sys.modules["flask_sqlalchemy"] = sqla_mod

# Stub flask_session
sess_mod = types.ModuleType("flask_session")
class FakeSession:
    def __init__(self, app=None): pass
sess_mod.Session = FakeSession
sys.modules["flask_session"] = sess_mod

# Stub pymysql
sys.modules["pymysql"] = types.ModuleType("pymysql")

from app import app

if __name__ == "__main__":
    with app.app_context():
        print("LUNA dev server starting…")
        print("Visit http://localhost:5000")
    app.run(debug=True, host="0.0.0.0", port=5000)
