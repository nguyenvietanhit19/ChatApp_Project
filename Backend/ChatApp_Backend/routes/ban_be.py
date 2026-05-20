from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from middleware.auth_middleware import verify_token
from db import get_db

router = APIRouter()


# =============================================
# SCHEMA
# =============================================
class GuiLoiMoiSchema(BaseModel):
    nguoi_nhan_id: int


# =============================================
# GET /ban-be — danh sách bạn bè đã kết bạn
# =============================================
@router.get("/")
async def danh_sach_ban_be(payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT n.nguoi_dung_id, n.ho_ten, n.avatar_url, n.dang_online, n.lan_hoat_dong_cuoi
               FROM BanBe b
               JOIN NguoiDung n ON (
                   CASE WHEN b.nguoi_gui_id = ? THEN b.nguoi_nhan_id
                        ELSE b.nguoi_gui_id END = n.nguoi_dung_id
               )
               WHERE (b.nguoi_gui_id = ? OR b.nguoi_nhan_id = ?)
               AND b.trang_thai = 'da_ket_ban'""",
            (payload["nguoi_dung_id"],
             payload["nguoi_dung_id"],
             payload["nguoi_dung_id"])
        )
        rows = cursor.fetchall()
        col = [d[0] for d in cursor.description]

        return [dict(zip(col, row)) for row in rows]

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# GET /ban-be/loi-moi — danh sách lời mời kết bạn
# =============================================
@router.get("/loi-moi")
async def danh_sach_loi_moi(payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT n.nguoi_dung_id, n.ho_ten, n.avatar_url, b.ngay_tao
               FROM BanBe b
               JOIN NguoiDung n ON b.nguoi_gui_id = n.nguoi_dung_id
               WHERE b.nguoi_nhan_id = ? AND b.trang_thai = 'cho_chap_nhan'""",
            (payload["nguoi_dung_id"],)
        )
        rows = cursor.fetchall()
        col = [d[0] for d in cursor.description]

        return [dict(zip(col, row)) for row in rows]

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# POST /ban-be/gui-loi-moi — gửi lời mời kết bạn
# =============================================
@router.post("/gui-loi-moi")
async def gui_loi_moi(data: GuiLoiMoiSchema, payload: dict = Depends(verify_token)):
    if data.nguoi_nhan_id == payload["nguoi_dung_id"]:
        raise HTTPException(status_code=400, detail="Không thể kết bạn với chính mình")

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        # Kiểm tra đã là bạn hoặc đã gửi lời mời chưa
        cursor.execute(
            """SELECT trang_thai FROM BanBe
               WHERE (nguoi_gui_id = ? AND nguoi_nhan_id = ?)
               OR (nguoi_gui_id = ? AND nguoi_nhan_id = ?)""",
            (payload["nguoi_dung_id"], data.nguoi_nhan_id,
             data.nguoi_nhan_id, payload["nguoi_dung_id"])
        )
        row = cursor.fetchone()

        if row:
            if row[0] == 'da_ket_ban':
                raise HTTPException(status_code=409, detail="Đã là bạn bè")
            if row[0] == 'cho_chap_nhan':
                raise HTTPException(status_code=409, detail="Đã gửi lời mời kết bạn")

        cursor.execute(
            """INSERT INTO BanBe (nguoi_gui_id, nguoi_nhan_id, trang_thai)
               VALUES (?, ?, 'cho_chap_nhan')""",
            (payload["nguoi_dung_id"], data.nguoi_nhan_id)
        )
        conn.commit()

        return {"thong_bao": "Đã gửi lời mời kết bạn"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# PUT /ban-be/chap-nhan/{ban_be_id}
# =============================================
@router.put("/chap-nhan/{nguoi_gui_id}")
async def chap_nhan_loi_moi(nguoi_gui_id: int, payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """UPDATE BanBe SET trang_thai = 'da_ket_ban'
               WHERE nguoi_gui_id = ? AND nguoi_nhan_id = ?
               AND trang_thai = 'cho_chap_nhan'""",
            (nguoi_gui_id, payload["nguoi_dung_id"])
        )

        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy lời mời")

        conn.commit()

        return {"thong_bao": "Đã chấp nhận lời mời kết bạn"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# PUT /ban-be/tu-choi/{nguoi_gui_id}
# =============================================
@router.put("/tu-choi/{nguoi_gui_id}")
async def tu_choi_loi_moi(nguoi_gui_id: int, payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """UPDATE BanBe SET trang_thai = 'bi_tu_choi'
               WHERE nguoi_gui_id = ? AND nguoi_nhan_id = ?
               AND trang_thai = 'cho_chap_nhan'""",
            (nguoi_gui_id, payload["nguoi_dung_id"])
        )

        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy lời mời")

        conn.commit()

        return {"thong_bao": "Đã từ chối lời mời kết bạn"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# DELETE /ban-be/{nguoi_dung_id} — xóa bạn bè
# =============================================
@router.delete("/{nguoi_dung_id}")
async def xoa_ban_be(nguoi_dung_id: int, payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """DELETE FROM BanBe
               WHERE ((nguoi_gui_id = ? AND nguoi_nhan_id = ?)
               OR (nguoi_gui_id = ? AND nguoi_nhan_id = ?))
               AND trang_thai = 'da_ket_ban'""",
            (payload["nguoi_dung_id"], nguoi_dung_id,
             nguoi_dung_id, payload["nguoi_dung_id"])
        )

        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy bạn bè")

        conn.commit()

        return {"thong_bao": "Đã xóa bạn bè"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()