import sqlite3
conn = sqlite3.connect('luna.db')
rows = conn.execute('SELECT user_id, user_age, user_gender, user_location FROM user_account').fetchall()
LOCATION_MAP = {'Urban':'DKI Jakarta','Suburban':'Jawa Barat','Rural':'Jawa Tengah'}
inserted = 0
for uid, age, gender, location in rows:
    province = LOCATION_MAP.get(location, 'DKI Jakarta')
    age_real = int(18 + float(age or 0.5) * 42)
    name = f'User {uid} ({gender}, {age_real}th)'
    password = uid.lower()
    conn.execute(
        "INSERT OR IGNORE INTO users (username,password,role,name,email,province,status) VALUES (?,?,?,?,?,?,'active')",
        (uid, password, 'customer', name, f'{uid.lower()}@luna.id', province)
    )
    inserted += 1
conn.commit()
print(f'Berhasil seed {inserted} User ID')
conn.close()