import sqlite3
import os

# Backup old database
if os.path.exists('inventum.db'):
    print("📦 Backing up old database...")
    os.rename('inventum.db', 'inventum_backup.db')
    print("✅ Backup created: inventum_backup.db")

# Now run the app to create new database
print("🔄 Creating new database with updated schema...")
from app import app, db

with app.app_context():
    db.create_all()
    print("✅ New database created successfully!")
    
# If you want to migrate data from old database, add code here
# Example:
# conn_old = sqlite3.connect('inventum_backup.db')
# conn_new = sqlite3.connect('inventum.db')
# ... migration code ...

print("🎉 Migration complete!")