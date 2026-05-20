import os
import jwt
from fastapi import Header, HTTPException
from dotenv import load_dotenv

load_dotenv()

async def verify_token(authorization: str = Header(...)):
    try:
        # Lấy token từ header "Authorization: Bearer <token>"
        parts = authorization.split()

        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise HTTPException(
                status_code=401,
                detail="Format token không đúng. Dùng: Bearer <token>"
            )

        token = parts[1]

        # Giải mã token
        payload = jwt.decode(
            token,
            os.getenv("JWT_SECRET_KEY"),
            algorithms=["HS256"]
        )

        # Kiểm tra có nguoi_dung_id trong token không
        if "nguoi_dung_id" not in payload:
            raise HTTPException(status_code=401, detail="Token không hợp lệ")

        return payload

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token đã hết hạn")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token không hợp lệ")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Không có quyền truy cập")