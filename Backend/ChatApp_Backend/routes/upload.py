import os
import uuid
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import FileResponse
from middleware.auth_middleware import verify_token
from db import get_db

router = APIRouter()

# Thư mục lưu file
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Loại file được phép upload
LOAI_ANH_VIDEO = [
    'image/jpeg', 'image/png', 'image/gif', 'image/webp',
    'video/mp4', 'video/quicktime', 'video/x-msvideo', 'video/webm'
]
LOAI_TEP = [
    'application/pdf',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/zip',
    'text/plain'
]
DUOI_ANH   = ['.jpg', '.jpeg', '.png', '.gif', '.webp']
DUOI_VIDEO = ['.mp4', '.mov', '.avi', '.webm']
DUOI_TEP   = ['.pdf', '.doc', '.docx', '.zip', '.txt']

# Giới hạn kích thước
KICH_THUOC_TOI_DA_ANH   = 10  * 1024 * 1024  # 10MB
KICH_THUOC_TOI_DA_VIDEO = 100 * 1024 * 1024  # 100MB
KICH_THUOC_TOI_DA_TEP   = 10  * 1024 * 1024  # 10MB


# =============================================
# POST /upload/anh/{nguoi_nhan_id} — upload ảnh/video
# =============================================
@router.post("/anh/{nguoi_nhan_id}")
async def upload_anh(
    nguoi_nhan_id: int,
    file: UploadFile = File(...),
    payload: dict = Depends(verify_token)
):
    phan_mo_rong = os.path.splitext(file.filename)[1].lower()

    if file.content_type not in LOAI_ANH_VIDEO:
        raise HTTPException(status_code=400, detail="Chỉ chấp nhận file ảnh hoặc video")

    if file.content_type.startswith('image/') and phan_mo_rong not in DUOI_ANH:
        raise HTTPException(status_code=400, detail="Định dạng ảnh không hợp lệ")

    if file.content_type.startswith('video/') and phan_mo_rong not in DUOI_VIDEO:
        raise HTTPException(status_code=400, detail="Định dạng video không hợp lệ")

    return await _luu_file(file, nguoi_nhan_id, payload)


# =============================================
# POST /upload/tep/{nguoi_nhan_id} — upload file
# =============================================
@router.post("/tep/{nguoi_nhan_id}")
async def upload_tep(
    nguoi_nhan_id: int,
    file: UploadFile = File(...),
    payload: dict = Depends(verify_token)
):
    phan_mo_rong = os.path.splitext(file.filename)[1].lower()

    if file.content_type not in LOAI_TEP or phan_mo_rong not in DUOI_TEP:
        raise HTTPException(status_code=400, detail="Loại file không được phép")

    return await _luu_file(file, nguoi_nhan_id, payload)


# =============================================
# HÀM DÙNG CHUNG — lưu file và tạo tin nhắn
# =============================================
async def _luu_file(file: UploadFile, nguoi_nhan_id: int, payload: dict):
    conn = None
    try:
        noi_dung = await file.read()

        # Kiểm tra kích thước theo từng loại
        if file.content_type.startswith('image/'):
            loai_tin_nhan = "hinh_anh"
            loai_tep_db   = "hinh_anh"
            if len(noi_dung) > KICH_THUOC_TOI_DA_ANH:
                raise HTTPException(status_code=400, detail="Ảnh quá lớn, tối đa 10MB")

        elif file.content_type.startswith('video/'):
            loai_tin_nhan = "video"
            loai_tep_db   = "video"
            if len(noi_dung) > KICH_THUOC_TOI_DA_VIDEO:
                raise HTTPException(status_code=400, detail="Video quá lớn, tối đa 100MB")

        else:
            loai_tin_nhan = "tep_tin"
            loai_tep_db   = "tep_tin"
            if len(noi_dung) > KICH_THUOC_TOI_DA_TEP:
                raise HTTPException(status_code=400, detail="File quá lớn, tối đa 10MB")

        # Tạo tên file ngẫu nhiên — lớp bảo mật 1
        phan_mo_rong = os.path.splitext(file.filename)[1]
        ten_file_moi = f"{uuid.uuid4().hex}{phan_mo_rong}"
        duong_dan    = os.path.join(UPLOAD_DIR, ten_file_moi)

        # Lưu file vào server
        with open(duong_dan, "wb") as f:
            f.write(noi_dung)

        conn = get_db()
        cursor = conn.cursor()

        # Tìm hoặc tạo cuộc trò chuyện
        cursor.execute(
            """SELECT cuoc_tro_chuyen_id FROM CuocTroChuyen
               WHERE (nguoi_a_id = ? AND nguoi_b_id = ?)
               OR    (nguoi_a_id = ? AND nguoi_b_id = ?)""",
            (payload["nguoi_dung_id"], nguoi_nhan_id,
             nguoi_nhan_id, payload["nguoi_dung_id"])
        )
        row = cursor.fetchone()

        if row:
            cuoc_tro_chuyen_id = row[0]
        else:
            cursor.execute(
                """INSERT INTO CuocTroChuyen (nguoi_a_id, nguoi_b_id)
                   VALUES (?, ?)""",
                (payload["nguoi_dung_id"], nguoi_nhan_id)
            )
            conn.commit()
            cuoc_tro_chuyen_id = cursor.execute("SELECT @@IDENTITY").fetchone()[0]

        # Tạo tin nhắn
        cursor.execute(
            """INSERT INTO TinNhan
               (cuoc_tro_chuyen_id, nguoi_gui_id, noi_dung, loai, trang_thai)
               VALUES (?, ?, NULL, ?, 'da_gui')""",
            (cuoc_tro_chuyen_id, payload["nguoi_dung_id"], loai_tin_nhan)
        )
        conn.commit()

        tin_nhan_id = cursor.execute("SELECT @@IDENTITY").fetchone()[0]

        # Lưu thông tin file vào TepDinhKem
        cursor.execute(
            """INSERT INTO TepDinhKem
               (tin_nhan_id, ten_tep, duong_dan, loai_tep, kich_thuoc)
               VALUES (?, ?, ?, ?, ?)""",
            (tin_nhan_id, file.filename, duong_dan, loai_tep_db, len(noi_dung))
        )
        conn.commit()

        # Cập nhật tin nhắn cuối trong cuộc trò chuyện
        cursor.execute(
            """UPDATE CuocTroChuyen
               SET tin_nhan_cuoi_id = ?, cap_nhat_luc = GETDATE()
               WHERE cuoc_tro_chuyen_id = ?""",
            (tin_nhan_id, cuoc_tro_chuyen_id)
        )
        conn.commit()

        return {
            "tin_nhan_id"        : int(tin_nhan_id),
            "cuoc_tro_chuyen_id" : int(cuoc_tro_chuyen_id),
            "ten_tep"            : file.filename,
            "loai_tin_nhan"      : loai_tin_nhan,
            "loai_tep"           : loai_tep_db,
            "kich_thuoc"         : len(noi_dung)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()


# =============================================
# GET /upload/file/{tep_dinh_id} — lấy file (lớp bảo mật 2)
# =============================================
@router.get("/file/{tep_dinh_id}")
async def lay_file(tep_dinh_id: int, payload: dict = Depends(verify_token)):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT td.duong_dan, td.ten_tep, t.cuoc_tro_chuyen_id
               FROM TepDinhKem td
               JOIN TinNhan t ON td.tin_nhan_id = t.tin_nhan_id
               WHERE td.tep_dinh_id = ?""",
            (tep_dinh_id,)
        )
        row = cursor.fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy file")

        duong_dan, ten_tep, cuoc_tro_chuyen_id = row

        # Kiểm tra quyền truy cập — lớp bảo mật 2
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

        if not os.path.exists(duong_dan):
            raise HTTPException(status_code=404, detail="File không tồn tại trên server")

        return FileResponse(duong_dan, filename=ten_tep)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()