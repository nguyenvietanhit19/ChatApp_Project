import os
from cryptography.fernet import Fernet
from dotenv import load_dotenv

load_dotenv()

def _get_fernet():
    key = os.getenv('ENCRYPTION_KEY')
    if not key:
        raise ValueError("Thiếu ENCRYPTION_KEY trong file .env")
    return Fernet(key.encode())

def ma_hoa(noi_dung: str) -> str:
    """Mã hóa nội dung tin nhắn trước khi lưu vào DB"""
    if not noi_dung:
        return noi_dung
    f = _get_fernet()
    return f.encrypt(noi_dung.encode('utf-8')).decode('utf-8')

def giai_ma(noi_dung_ma_hoa: str) -> str:
    """Giải mã nội dung tin nhắn khi lấy từ DB ra"""
    if not noi_dung_ma_hoa:
        return noi_dung_ma_hoa
    f = _get_fernet()
    return f.decrypt(noi_dung_ma_hoa.encode('utf-8')).decode('utf-8')


# if __name__ == "__main__":
#     noi_dung_goc = "xin chào bạn!"
#
#     ma_hoa_roi = ma_hoa(noi_dung_goc)
#     print(f"Sau mã hóa : {ma_hoa_roi}")
#
#     giai_ma_roi = giai_ma(ma_hoa_roi)
#     print(f"Sau giải mã: {giai_ma_roi}")