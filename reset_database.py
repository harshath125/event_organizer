import os
import sys

# Force delete old database
db_file = 'inventum.db'

print("🗑️ Deleting old database...")
if os.path.exists(db_file):
    try:
        os.remove(db_file)
        print("✅ Old database deleted")
    except:
        print("❌ Could not delete database. Please close all applications using it.")
        sys.exit(1)
else:
    print("📌 No old database found")

# Now create new database with correct schema
print("🔨 Creating new database with updated schema...")

from app import app, db
from models import User

with app.app_context():
    # Drop all tables first (extra safety)
    db.drop_all()
    
    # Create all tables with new schema
    db.create_all()
    
    # Create default admin
    admin = User(
        roll_number='ADMIN001',
        name='Admin',
        email='admin@anits.edu',
        phone='9999999999',
        department='Administration',
        year=4,
        batch='ADMIN-2024',
        role='admin'
    )
    admin.set_password('admin123')
    db.session.add(admin)
    db.session.commit()
    
    print("✅ Database created successfully!")
    print("✅ Default admin created - Email: admin@anits.edu, Password: admin123")
    print("🚀 You can now run: python app.py")