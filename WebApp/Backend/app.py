import os
import time
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    from backend.inference import scan_texts, compare_methods, RISK_THRESHOLD, DEVICE
    from backend.database import (
        save_scan_history,
        get_scan_history,
        get_audit_trail,
        get_scan_detail,
        delete_scan_history,
        hard_delete_audit_item,
        hard_delete_all_audit,
        get_dashboard_stats,
    )
except ImportError:
    from inference import scan_texts, compare_methods, RISK_THRESHOLD, DEVICE
    from database import (
        save_scan_history,
        get_scan_history,
        get_audit_trail,
        get_scan_detail,
        delete_scan_history,
        hard_delete_audit_item,
        hard_delete_all_audit,
        get_dashboard_stats,
    )

BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
STATIC_DIR = FRONTEND_DIR / "static"

FRONTEND_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_FIXED_IP = os.getenv("FIXED_CLIENT_IP", "127.0.0.1")
ADMIN_DELETE_KEY = os.getenv("ADMIN_DELETE_KEY", "admin123")

app = FastAPI(
    title="Social Engineering NLP Detector API",
    description="Hệ thống phát hiện tấn công Social Engineering qua văn bản tiếng Việt (Hybrid MLP)",
    version="1.2.2",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:2711",
        "http://localhost:2711",
        "http://127.0.0.1:5500",
        "http://localhost:5500",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount /static cho frontend/static (nếu có tài nguyên riêng)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _resolve_client_ip(request: Request, custom_ip: Optional[str] = None) -> str:
    if custom_ip and custom_ip.strip():
        return custom_ip.strip()
    if DEFAULT_FIXED_IP:
        return DEFAULT_FIXED_IP
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"


def _resolve_frontend_asset(filename: str) -> Optional[Path]:
    safe_name = Path(filename).name
    if safe_name != filename:
        return None
    direct_file = FRONTEND_DIR / safe_name
    if direct_file.is_file():
        return direct_file
    static_file = STATIC_DIR / safe_name
    if static_file.is_file():
        return static_file
    return None


def _verify_admin(x_admin_key: Optional[str]) -> None:
    if not x_admin_key or x_admin_key.strip() != ADMIN_DELETE_KEY:
        raise HTTPException(
            status_code=403,
            detail="Từ chối quyền truy cập: chỉ Admin thiết bị mới có quyền xóa lịch sử lưu trữ.",
        )


@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return HTMLResponse(
        "<h3>Backend FastAPI đang hoạt động!</h3>"
        "<p>Chưa tìm thấy <code>frontend/index.html</code>. "
        "Truy cập <a href='/docs'>/docs</a> để kiểm thử API.</p>"
    )


@app.get("/style.css")
async def serve_style_css():
    asset = _resolve_frontend_asset("style.css")
    if not asset:
        raise HTTPException(status_code=404, detail="Không tìm thấy style.css")
    return FileResponse(str(asset), media_type="text/css")


@app.get("/script.js")
async def serve_script_js():
    asset = _resolve_frontend_asset("script.js")
    if not asset:
        raise HTTPException(status_code=404, detail="Không tìm thấy script.js")
    return FileResponse(str(asset), media_type="application/javascript")


class ScanRequest(BaseModel):
    mode: str = Field(default="single", description="'single' | 'batch_list' | 'document'")
    text: Optional[str] = Field(default=None, description="Dùng cho mode 'single' và 'document'")
    texts: Optional[List[str]] = Field(default=None, description="Dùng cho mode 'batch_list'")
    client_ip: Optional[str] = Field(default=None, description="Địa chỉ IP cố định gán cho văn bản")
    risk_threshold: float = Field(default=RISK_THRESHOLD, ge=0.0, le=1.0)
    group_threshold: float = Field(default=0.50, ge=0.0, le=1.0)
    lever_threshold: float = Field(default=0.45, ge=0.0, le=1.0)


class CompareRequest(BaseModel):
    text: str = Field(..., description="Nội dung văn bản cần đối chiếu giữa các phương pháp")
    risk_threshold: float = Field(default=RISK_THRESHOLD, ge=0.0, le=1.0)


@app.get("/api/health")
async def api_health():
    return {
        "status": "ok",
        "device": DEVICE,
        "risk_threshold": RISK_THRESHOLD,
        "fixed_ip": DEFAULT_FIXED_IP,
    }


@app.post("/api/scan")
async def api_scan(payload: ScanRequest, request: Request):
    start_t = time.time()
    assigned_ip = _resolve_client_ip(request, payload.client_ip)

    if payload.mode == "batch_list":
        clean_list = [t.strip() for t in (payload.texts or []) if t and t.strip()]
        if not clean_list:
            raise HTTPException(status_code=400, detail="Danh sách văn bản không được rỗng.")
        results = scan_texts(
            clean_list,
            mode="batch_list",
            risk_threshold=payload.risk_threshold,
            group_threshold=payload.group_threshold,
            lever_threshold=payload.lever_threshold,
        )
        raw_input_str = "\n".join(clean_list)
    elif payload.mode in ("single", "document"):
        raw_input_str = (payload.text or "").strip()
        if not raw_input_str:
            raise HTTPException(status_code=400, detail="Nội dung văn bản không được rỗng.")
        results = scan_texts(
            raw_input_str,
            mode=payload.mode,
            risk_threshold=payload.risk_threshold,
            group_threshold=payload.group_threshold,
            lever_threshold=payload.lever_threshold,
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="Chế độ quét không hợp lệ. Chỉ nhận 'single', 'batch_list' hoặc 'document'.",
        )

    elapsed_ms = round((time.time() - start_t) * 1000, 2)

    try:
        saved_meta = save_scan_history(
            mode=payload.mode,
            raw_input=raw_input_str,
            results=results,
            elapsed_ms=elapsed_ms,
            client_ip=assigned_ip,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi lưu lịch sử vào SQL Server: {e}")

    return {
        "status": "success",
        "ma_phien": saved_meta["ma_phien"],
        "thu_tu_hien_thi": saved_meta["thu_tu_hien_thi"],
        "dia_chi_ip": saved_meta["dia_chi_ip"],
        "mode": payload.mode,
        "inference_time_ms": elapsed_ms,
        "results": results,
    }


@app.post("/api/compare")
async def api_compare(payload: CompareRequest):
    raw_text = (payload.text or "").strip()
    if not raw_text:
        raise HTTPException(status_code=400, detail="Nội dung văn bản không được rỗng.")
    try:
        comparison = compare_methods(raw_text, risk_threshold=payload.risk_threshold)
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi khi so sánh đa phương pháp: {e}")

    return {"status": "success", "comparison": comparison}


@app.get("/api/history")
async def api_get_history(limit: int = 100):
    try:
        return {"status": "success", "items": get_scan_history(limit=limit)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi truy vấn lịch sử SQL Server: {e}")


@app.get("/api/audit-trail")
async def api_get_audit_trail(limit: int = 200):
    try:
        return {"status": "success", "items": get_audit_trail(limit=limit)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi truy vấn dấu vết SQL Server: {e}")


@app.get("/api/history/{ma_phien}")
async def api_get_history_detail(ma_phien: int):
    try:
        detail = get_scan_detail(ma_phien)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi truy vấn chi tiết SQL Server: {e}")

    if not detail:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy phiên quét #{ma_phien}")

    chi_tiet = detail.get("chi_tiet") or []
    if chi_tiet:
        texts = [item["NoiDungCau"] for item in chi_tiet]
        re_analyzed = scan_texts(texts, mode="batch_list")
        for item, xai in zip(chi_tiet, re_analyzed):
            item["group_analysis"] = xai.get("group_analysis", {})
            item["evidence_spans"] = xai.get("evidence_spans", [])
            if not item.get("DonBayTamLy"):
                item["DonBayTamLy"] = xai.get("active_levers", [])

    return {"status": "success", "data": detail}


@app.delete("/api/history/{ma_phien}")
async def api_delete_history(ma_phien: int):
    try:
        deleted = delete_scan_history(ma_phien)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi xóa khỏi danh sách SQL Server: {e}")

    if not deleted:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy phiên quét #{ma_phien}")
    return {
        "status": "success",
        "message": f"Đã xóa phiên #{ma_phien} khỏi danh sách hiển thị (vẫn lưu dấu vết trong SQL Server).",
    }


@app.delete("/api/audit-trail/{ma_phien}")
async def api_delete_audit_item(
    ma_phien: int,
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
):
    _verify_admin(x_admin_key)
    try:
        deleted = hard_delete_audit_item(ma_phien)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi xóa dấu vết SQL Server: {e}")

    if not deleted:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy dấu vết #{ma_phien}")
    return {"status": "success", "message": f"Admin đã xóa vĩnh viễn phiên #{ma_phien}."}


@app.delete("/api/audit-trail")
async def api_delete_all_audit(
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
):
    _verify_admin(x_admin_key)
    try:
        count = hard_delete_all_audit()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi xóa toàn bộ dấu vết SQL Server: {e}")

    return {"status": "success", "message": f"Admin đã xóa vĩnh viễn toàn bộ {count} phiên lưu trữ."}


@app.get("/api/stats")
async def api_stats():
    try:
        return {"status": "success", "stats": get_dashboard_stats()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi thống kê SQL Server: {e}")
from fastapi.responses import FileResponse

@app.get("/logo.png")
def get_logo():
    return FileResponse("frontend/logo.png")  # Sửa đúng đường dẫn thư mục chứa logo.png nếu khác
