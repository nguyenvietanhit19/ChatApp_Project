from fastapi import FastAPI
from routes import auth, ban_be, tin_nhan, upload, quen_mat_khau
import uvicorn

app = FastAPI()

app.include_router(auth.router,         prefix="/auth")
app.include_router(ban_be.router,       prefix="/ban-be")
app.include_router(tin_nhan.router,     prefix="/tin-nhan")
app.include_router(upload.router,       prefix="/upload")
app.include_router(quen_mat_khau.router, prefix="/quen-mat-khau")

@app.get("/")
async def root():
    return {"message": "Chat App API đang chạy!"}

if __name__ == "__main__":
    uvicorn.run("main:app", reload=True)