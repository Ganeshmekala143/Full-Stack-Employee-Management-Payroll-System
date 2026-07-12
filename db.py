import os
import pymongo
from pathlib import Path
from dotenv import load_dotenv

# Load env variables in case db.py is imported in standalone scripts
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR.parent / '.env')

MONGO_URI = os.getenv('MONGO_URI')
if not MONGO_URI:
    MONGO_URI = "mongodb+srv://ganeshmekala608_db_user:Ganesh%40143@cluster0.vfipasx.mongodb.net/"

client = pymongo.MongoClient(MONGO_URI)
# Use 'employee_payroll_db' as database
db = client['employee_payroll_db']

# Collections
employees_col = db['employees']
departments_col = db['departments']
attendance_col = db['attendance']
payroll_col = db['payroll']
payslips_col = db['payslips']

def get_next_id(collection, id_field_name, start_id=101):
    """
    Finds the document with the maximum value of id_field_name and returns that value + 1.
    If no documents exist, returns start_id.
    """
    max_doc = collection.find_one(sort=[(id_field_name, -1)])
    if max_doc and id_field_name in max_doc:
        try:
            return int(max_doc[id_field_name]) + 1
        except (ValueError, TypeError):
            pass
    return start_id

def serialize_doc(doc):
    """Converts MongoDB BSON document to a standard JSON-serializable Python dict."""
    if not doc:
        return None
    doc = dict(doc)
    if '_id' in doc:
        doc['_id'] = str(doc['_id'])
    return doc

def serialize_docs(docs):
    """Converts a cursor or list of MongoDB documents into standard serializable dicts."""
    return [serialize_doc(d) for d in docs]
