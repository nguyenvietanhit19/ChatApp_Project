import os
import random
import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import bcrypt
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv

from db import get_db

load_dotenv()

router = APIRouter()


# =============================================
# HÀM GỬI EMAIL — dùng chung cho cả auth
# =============================================
def gui_mail(den: str, ma_xac_nhan: str, tieu_de: str = 'Mã xác nhận'):
    try:
        email_gui = os.getenv('MAIL_EMAIL')
        mat_khau_app = os.getenv('MAIL_PASSWORD')

        msg = MIMEMultipart()
        msg['From'] = email_gui
        msg['To'] = den
        msg['Subject'] = tieu_de

        noi_dung = f"""
        <h2>Chat App</h2>
        <p>Mã xác nhận của bạn là:</p>
        <h1 style="color: #E24B4A; letter-spacing: 8px;">{ma_xac_nhan}</h1>
        <p>Mã có hiệu lực trong <strong>10 phút</strong>.</p>
        <p>Nếu bạn không yêu cầu điều này, hãy bỏ qua email này.</p>
        """

        msg.attach(MIMEText(noi_dung, 'html'))

        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(email_gui, mat_khau_app)
        server.send_message(msg)
        server.quit()

        return True
    except Exception as e:
        print(f"Lỗi gửi mail: {e}")
        return False


# =============================================
# SCHEMA
# =============================================
class QuenMatKhauSchema(BaseModel):
    email: str

class DatLaiMatKhauSchema(BaseModel):
    email: str
    ma_xac_nhan: str
    mat_khau_moi: str


# =============================================
# POST /quen-mat-khau/gui-ma
# =============================================
@router.post("/gui-ma")
async def gui_ma(data: QuenMatKhauSchema):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT nguoi_dung_id FROM NguoiDung WHERE email = ? AND da_xac_nhan = 1",
            (data.email,)
        )
        row = cursor.fetchone()

        # Trả về thành công dù email có tồn tại hay không
        # để tránh lộ thông tin
        if not row:
            return {"thong_bao": "Nếu email tồn tại, mã xác nhận sẽ được gửi"}

        nguoi_dung_id = row[0]
        ma = str(random.randint(100000, 999999))
        het_han = datetime.datetime.now() + datetime.timedelta(minutes=10)

        cursor.execute(
            """UPDATE NguoiDung SET ma_xac_nhan = ?, ma_het_han = ?
               WHERE nguoi_dung_id = ?""",
            (ma, het_han, nguoi_dung_id)
        )
        conn.commit()

        thanh_cong = gui_mail(data.email, ma, tieu_de='Mã xác nhận đặt lại mật khẩu')
        if not thanh_cong:
            raise HTTPException(status_code=500, detail="Không thể gửi email, thử lại sau")

        return {"thong_bao": "Mã xác nhận đã được gửi về email của bạn"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# POST /quen-mat-khau/dat-lai
# =============================================
@router.post("/dat-lai-mat-khau")
async def dat_lai_mat_khau(data: DatLaiMatKhauSchema):
    if len(data.mat_khau_moi) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu mới phải có ít nhất 6 ký tự")

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT nguoi_dung_id, ma_xac_nhan, ma_het_han
               FROM NguoiDung WHERE email = ?""",
            (data.email,)
        )
        row = cursor.fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Email không tồn tại")

        nguoi_dung_id, ma_luu, het_han = row

        if not ma_luu:
            raise HTTPException(status_code=400, detail="Chưa yêu cầu đặt lại mật khẩu")

        if data.ma_xac_nhan != ma_luu:
            raise HTTPException(status_code=400, detail="Mã xác nhận không đúng")

        if datetime.datetime.now() > het_han:
            cursor.execute(
                """UPDATE NguoiDung SET ma_xac_nhan = NULL, ma_het_han = NULL
                   WHERE nguoi_dung_id = ?""",
                (nguoi_dung_id,)
            )
            conn.commit()
            raise HTTPException(status_code=400, detail="Mã đã hết hạn, vui lòng yêu cầu mã mới")

        hash_mk = bcrypt.hashpw(
            data.mat_khau_moi.encode('utf-8'),
            bcrypt.gensalt()
        ).decode('utf-8')

        cursor.execute(
            """UPDATE NguoiDung SET mat_khau = ?, ma_xac_nhan = NULL, ma_het_han = NULL
               WHERE nguoi_dung_id = ?""",
            (hash_mk, nguoi_dung_id)
        )
        conn.commit()

        return {"thong_bao": "Đổi mật khẩu thành công, vui lòng đăng nhập lại"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()