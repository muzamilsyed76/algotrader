import sqlite3

db = sqlite3.connect("algotrader.db")

def one(sql):
    return db.execute(sql).fetchone()[0]

print("Total signups:", one("SELECT COUNT(*) FROM users"))
print("Total logins :", one("SELECT COUNT(*) FROM activity_log WHERE action='LOGIN'"))

print("\nUsers (username, email, signup, last login)")
for row in db.execute("SELECT username, email, datetime(created_at,'+5 hours','+30 minutes'), "
                      "last_login FROM users ORDER BY id"):
    print(row)

print("\nLast 15 activities")
for row in db.execute("SELECT u.username, a.action, datetime(a.created_at,'+5 hours','+30 minutes') "
                      "FROM activity_log a JOIN users u ON u.id=a.user_id "
                      "ORDER BY a.id DESC LIMIT 15"):
    print(row)
db.close()
