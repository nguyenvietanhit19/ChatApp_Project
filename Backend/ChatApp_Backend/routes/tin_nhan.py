from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from middleware.auth_middleware import verify_token
from encryption import ma_hoa, giai_ma
from db import get_db

router = APIRouter()


# =============================================
# SCHEMA
# =============================================
class TaoTinNhanSchema(BaseModel):
    nguoi_nhan_id: int
    noi_dung: str


# =============================================
# GET /tin-nhan/cuoc-tro-chuyen — danh sách cuộc trò chuyện
# =============================================
@router.get("/cuoc-tro-chuyen")
async def danh_sach_cuoc_tro_chuyen(payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT 
                c.cuoc_tro_chuyen_id,
                c.cap_nhat_luc,
                n.nguoi_dung_id,
                n.ho_ten,
                n.avatar_url,
                n.dang_online,
                t.noi_dung,
                t.loai,
                t.gui_luc
               FROM CuocTroChuyen c
               JOIN NguoiDung n ON (
                   CASE WHEN c.nguoi_a_id = ? THEN c.nguoi_b_id
                        ELSE c.nguoi_a_id 
                        END = n.nguoi_dung_id
               )
               LEFT JOIN TinNhan t ON c.tin_nhan_cuoi_id = t.tin_nhan_id
               WHERE c.nguoi_a_id = ? OR c.nguoi_b_id = ?
               ORDER BY c.cap_nhat_luc DESC""",
            (payload["nguoi_dung_id"],
             payload["nguoi_dung_id"],
             payload["nguoi_dung_id"])
        )
        rows = cursor.fetchall()
        col = [d[0] for d in cursor.description]
        result = []

        for row in rows:
            item = dict(zip(col, row))
            # Giải mã tin nhắn cuối để hiển thị preview
            if item["noi_dung"] and item["loai"] == "van_ban":
                item["noi_dung"] = giai_ma(item["noi_dung"])
            result.append(item)

        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# GET /tin-nhan/{cuoc_tro_chuyen_id} — lịch sử tin nhắn
# =============================================
@router.get("/{cuoc_tro_chuyen_id}")
async def lay_tin_nhan(
    cuoc_tro_chuyen_id: int,
    trang: int = 1,
    payload: dict = Depends(verify_token)
):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        # Kiểm tra user có trong cuộc trò chuyện không
        cursor.execute(
            """SELECT cuoc_tro_chuyen_id FROM CuocTroChuyen
               WHERE cuoc_tro_chuyen_id = ?
               AND (nguoi_a_id = ? OR nguoi_b_id = ?)""",
            (cuoc_tro_chuyen_id,
             payload["nguoi_dung_id"],
             payload["nguoi_dung_id"])
        )
        if not cursor.fetchone():
            raise HTTPException(status_code=403, detail="Không có quyền truy cập")

        # Phân trang — mỗi trang 20 tin nhắn
        offset = (trang - 1) * 20
        cursor.execute(
            """SELECT t.tin_nhan_id, t.nguoi_gui_id, t.noi_dung,
                      t.loai, t.trang_thai, t.gui_luc,
                      n.ho_ten, n.avatar_url
               FROM TinNhan t
               JOIN NguoiDung n ON t.nguoi_gui_id = n.nguoi_dung_id
               WHERE t.cuoc_tro_chuyen_id = ?
               ORDER BY t.gui_luc DESC
               OFFSET ? ROWS FETCH NEXT 20 ROWS ONLY""",
            (cuoc_tro_chuyen_id, offset)
        )
        rows = cursor.fetchall()
        col = [d[0] for d in cursor.description]
        result = []

        for row in rows:
            item = dict(zip(col, row))
            # Giải mã nội dung tin nhắn văn bản
            if item["noi_dung"] and item["loai"] == "van_ban":
                item["noi_dung"] = giai_ma(item["noi_dung"])
            result.append(item)

        # Cập nhật trạng thái da_xem
        cursor.execute(
            """UPDATE TinNhan SET trang_thai = 'da_xem'
               WHERE cuoc_tro_chuyen_id = ?
               AND nguoi_gui_id != ?
               AND trang_thai = 'da_gui'""",
            (cuoc_tro_chuyen_id, payload["nguoi_dung_id"])
        )
        conn.commit()

        return result

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# POST /tin-nhan — gửi tin nhắn văn bản
# =============================================
@router.post("/")
async def gui_tin_nhan(data: TaoTinNhanSchema, payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        # Tìm hoặc tạo cuộc trò chuyện
        cursor.execute(
            """SELECT cuoc_tro_chuyen_id FROM CuocTroChuyen
               WHERE (nguoi_a_id = ? AND nguoi_b_id = ?)
               OR (nguoi_a_id = ? AND nguoi_b_id = ?)""",
            (payload["nguoi_dung_id"], data.nguoi_nhan_id,
             data.nguoi_nhan_id, payload["nguoi_dung_id"])
        )
        row = cursor.fetchone()

        if row:
            cuoc_tro_chuyen_id = row[0]
        else:
            cursor.execute(
                """INSERT INTO CuocTroChuyen (nguoi_a_id, nguoi_b_id)
                   VALUES (?, ?)""",
                (payload["nguoi_dung_id"], data.nguoi_nhan_id)
            )
            conn.commit()
            cuoc_tro_chuyen_id = cursor.execute(
                "SELECT @@IDENTITY"
            ).fetchone()[0]

        # Mã hóa nội dung tin nhắn
        noi_dung_ma_hoa = ma_hoa(data.noi_dung)

        # Lưu tin nhắn
        cursor.execute(
            """INSERT INTO TinNhan
               (cuoc_tro_chuyen_id, nguoi_gui_id, noi_dung, loai, trang_thai)
               VALUES (?, ?, ?, 'van_ban', 'da_gui')""",
            (cuoc_tro_chuyen_id, payload["nguoi_dung_id"], noi_dung_ma_hoa)
        )
        conn.commit()

        tin_nhan_id = cursor.execute("SELECT @@IDENTITY").fetchone()[0]

        # Cập nhật tin nhắn cuối trong cuộc trò chuyện
        cursor.execute(
            """UPDATE CuocTroChuyen
               SET tin_nhan_cuoi_id = ?, cap_nhat_luc = GETDATE()
               WHERE cuoc_tro_chuyen_id = ?""",
            (tin_nhan_id, cuoc_tro_chuyen_id)
        )
        conn.commit()

        return {
            "tin_nhan_id": int(tin_nhan_id),
            "cuoc_tro_chuyen_id": int(cuoc_tro_chuyen_id),
            "noi_dung": data.noi_dung,  # trả về nội dung gốc cho Flutter
            "loai": "van_ban",
            "trang_thai": "da_gui"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()