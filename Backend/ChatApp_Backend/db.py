import pyodbc
import os
from dotenv import load_dotenv

load_dotenv()

def get_db():
    conn = pyodbc.connect(
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={os.getenv('DB_SERVER')};"
        f"DATABASE={os.getenv('DB_NAME')};"
        f"UID={os.getenv('DB_USER')};"
        f"PWD={os.getenv('DB_PASSWORD')}"
    )
    return conn

# if __name__ == "__main__":
#     try:
#         conn = get_db()
#         print("Kết nối SQL Server thành công!")
#         conn.close()
#     except Exception as e:
#         print(f"Lỗi kết nối: {e}")