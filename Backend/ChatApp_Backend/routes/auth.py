import os
import datetime
import random

import bcrypt
import jwt
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from dotenv import load_dotenv

from db import get_db
from middleware.auth_middleware import verify_token
from routes.quen_mat_khau import gui_mail

load_dotenv()

router = APIRouter()


# =============================================
# SCHEMA
# =============================================
class GuiMaDangKySchema(BaseModel):
    email: str
    mat_khau: str
    ho_ten: str

class XacNhanDangKySchema(BaseModel):
    email: str
    ma_xac_nhan: str

class DangNhapSchema(BaseModel):
    email: str
    mat_khau: str

class DoiMatKhauSchema(BaseModel):
    mat_khau_cu: str
    mat_khau_moi: str

class CapNhatThongTinSchema(BaseModel):
    ho_ten: str


# =============================================
# BƯỚC 1: GỬI MÃ XÁC NHẬN EMAIL
# POST /auth/gui-ma-dang-ky
# =============================================
@router.post("/gui-ma-dang-ky")
async def gui_ma_dang_ky(data: GuiMaDangKySchema):
    if len(data.mat_khau) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu phải có ít nhất 6 ký tự")

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT nguoi_dung_id, da_xac_nhan FROM NguoiDung WHERE email = ?",
            (data.email,)
        )
        row = cursor.fetchone()

        ma = str(random.randint(100000, 999999))
        het_han = datetime.datetime.now() + datetime.timedelta(minutes=10)
        hash_mk = bcrypt.hashpw(
            data.mat_khau.encode('utf-8'),
            bcrypt.gensalt()
        ).decode('utf-8')

        if row:
            nguoi_dung_id, da_xac_nhan = row

            if da_xac_nhan:
                raise HTTPException(status_code=409, detail="Email đã được đăng ký")

            cursor.execute(
                """UPDATE NguoiDung
                   SET ho_ten = ?, mat_khau = ?, ma_xac_nhan = ?, ma_het_han = ?
                   WHERE nguoi_dung_id = ?""",
                (data.ho_ten, hash_mk, ma, het_han, nguoi_dung_id)
            )
        else:
            cursor.execute(
                """INSERT INTO NguoiDung
                   (email, mat_khau, ho_ten, da_xac_nhan, ma_xac_nhan, ma_het_han)
                   VALUES (?, ?, ?, 0, ?, ?)""",
                (data.email, hash_mk, data.ho_ten, ma, het_han)
            )

        conn.commit()

        thanh_cong = gui_mail(data.email, ma, tieu_de='Mã xác nhận đăng ký tài khoản')
        if not thanh_cong:
            raise HTTPException(status_code=500, detail="Không thể gửi email, thử lại sau")

        return {"thong_bao": "Mã xác nhận đã gửi về email, có hiệu lực 10 phút"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# BƯỚC 2: XÁC NHẬN MÃ → KÍCH HOẠT TÀI KHOẢN
# POST /auth/dang-ky
# =============================================
@router.post("/dang-ky")
async def dang_ky(data: XacNhanDangKySchema):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT nguoi_dung_id, da_xac_nhan, ma_xac_nhan, ma_het_han
               FROM NguoiDung WHERE email = ?""",
            (data.email,)
        )
        row = cursor.fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Email không tồn tại, vui lòng gửi mã trước")

        nguoi_dung_id, da_xac_nhan, ma_luu, het_han = row

        if da_xac_nhan:
            raise HTTPException(status_code=409, detail="Tài khoản đã được kích hoạt, vui lòng đăng nhập")

        if not ma_luu:
            raise HTTPException(status_code=400, detail="Chưa yêu cầu gửi mã, vui lòng thực hiện bước 1")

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

        cursor.execute(
            """UPDATE NguoiDung
               SET da_xac_nhan = 1, ma_xac_nhan = NULL, ma_het_han = NULL
               WHERE nguoi_dung_id = ?""",
            (nguoi_dung_id,)
        )
        conn.commit()

        return {"thong_bao": "Đăng ký thành công, vui lòng đăng nhập"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# POST /auth/dang-nhap
# =============================================
@router.post("/dang-nhap")
async def dang_nhap(data: DangNhapSchema):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT nguoi_dung_id, mat_khau, ho_ten, avatar_url, da_xac_nhan
               FROM NguoiDung WHERE email = ?""",
            (data.email,)
        )
        row = cursor.fetchone()

        if not row:
            raise HTTPException(status_code=401, detail="Email hoặc mật khẩu sai")

        nguoi_dung_id, hash_mk, ho_ten, avatar_url, da_xac_nhan = row

        if not da_xac_nhan:
            raise HTTPException(status_code=403, detail="Tài khoản chưa xác nhận email")

        if not bcrypt.checkpw(data.mat_khau.encode('utf-8'), hash_mk.encode('utf-8')):
            raise HTTPException(status_code=401, detail="Email hoặc mật khẩu sai")

        # Cập nhật trạng thái online
        cursor.execute(
            """UPDATE NguoiDung SET dang_online = 1, lan_hoat_dong_cuoi = GETDATE()
               WHERE nguoi_dung_id = ?""",
            (nguoi_dung_id,)
        )
        conn.commit()

        token = jwt.encode(
            {
                "nguoi_dung_id": nguoi_dung_id,
                "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7)
            },
            os.getenv("JWT_SECRET_KEY"),
            algorithm="HS256"
        )

        return {
            "token": token,
            "ho_ten": ho_ten,
            "avatar_url": avatar_url,
            "nguoi_dung_id": nguoi_dung_id
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# GET /auth/toi
# =============================================
@router.get("/toi")
async def xem_thong_tin(payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT nguoi_dung_id, email, ho_ten, avatar_url,
                      dang_online, lan_hoat_dong_cuoi, ngay_tao
               FROM NguoiDung WHERE nguoi_dung_id = ?""",
            (payload["nguoi_dung_id"],)
        )
        row = cursor.fetchone()
        col = [d[0] for d in cursor.description]

        return dict(zip(col, row))

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# PUT /auth/toi
# =============================================
@router.put("/toi")
async def cap_nhat_thong_tin(data: CapNhatThongTinSchema, payload: dict = Depends(verify_token)):
    if not data.ho_ten.strip():
        raise HTTPException(status_code=400, detail="Thiếu họ tên")

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            "UPDATE NguoiDung SET ho_ten = ? WHERE nguoi_dung_id = ?",
            (data.ho_ten.strip(), payload["nguoi_dung_id"])
        )
        conn.commit()

        return {"thong_bao": "Cập nhật thành công"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# PUT /auth/doi-mat-khau
# =============================================
@router.put("/doi-mat-khau")
async def doi_mat_khau(data: DoiMatKhauSchema, payload: dict = Depends(verify_token)):
    if len(data.mat_khau_moi) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu mới phải có ít nhất 6 ký tự")

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT mat_khau FROM NguoiDung WHERE nguoi_dung_id = ?",
            (payload["nguoi_dung_id"],)
        )
        row = cursor.fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")

        if not bcrypt.checkpw(data.mat_khau_cu.encode('utf-8'), row[0].encode('utf-8')):
            raise HTTPException(status_code=400, detail="Mật khẩu cũ không đúng")

        hash_moi = bcrypt.hashpw(
            data.mat_khau_moi.encode('utf-8'),
            bcrypt.gensalt()
        ).decode('utf-8')

        cursor.execute(
            "UPDATE NguoiDung SET mat_khau = ? WHERE nguoi_dung_id = ?",
            (hash_moi, payload["nguoi_dung_id"])
        )
        conn.commit()

        return {"thong_bao": "Đổi mật khẩu thành công"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# POST /auth/dang-xuat
# =============================================
@router.post("/dang-xuat")
async def dang_xuat(payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """UPDATE NguoiDung 
               SET dang_online = 0, lan_hoat_dong_cuoi = GETDATE()
               WHERE nguoi_dung_id = ?""",
            (payload["nguoi_dung_id"],)
        )
        conn.commit()

        return {"thong_bao": "Đăng xuất thành công"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()