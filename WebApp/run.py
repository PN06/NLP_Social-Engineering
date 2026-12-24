import importlib.util
import os
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
MODELS_DIR = BACKEND_DIR / "models"

os.chdir(ROOT_DIR)
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

HOST = os.getenv("APP_HOST", "127.0.0.1")
PORT = int(os.getenv("APP_PORT", "2711"))
URL = f"http://{HOST}:{PORT}"
HEALTH_URL = f"{URL}/api/health"

# Mặc định tắt reload khi chạy để tránh sập/nạp lại mô hình giữa chừng.
# Nếu muốn bật lại khi đang sửa code backend, đặt biến môi trường APP_RELOAD=1.
ENABLE_RELOAD = os.getenv("APP_RELOAD", "0").strip().lower() in {"1", "true", "yes"}
AUTO_OPEN_BROWSER = os.getenv("APP_OPEN_BROWSER", "1").strip().lower() in {"1", "true", "yes"}

REQUIRED_CODE_FILES = ["app.py", "inference.py", "database.py"]
REQUIRED_MODEL_FILES = [
    "best_mlp_se_5class.pt",
    "multilabel_4groups_mlp.pt",
    "multilabel_16_levers_mlp.pt",
    "tfidf_vec.pkl",
    "psych_scaler.pkl",
    "deployment_config.json",
]
OPTIONAL_MODEL_FILES = [
    "compare_models.pkl",
]


def check_environment() -> bool:
    print("=" * 70)
    print("KHỞI ĐỘNG HỆ THỐNG PHÁT HIỆN TẤN CÔNG SOCIAL ENGINEERING (HYBRID MLP)")
    print("=" * 70)

    # 1. Kiểm tra file code lõi trong backend/
    missing_code = [f for f in REQUIRED_CODE_FILES if not (BACKEND_DIR / f).exists()]
    if missing_code:
        print(f"[LỖI] Thiếu file code trong '{BACKEND_DIR}':")
        for f in missing_code:
            print(f"   - {f}")
        print("-> Hãy đặt đầy đủ app.py, inference.py, database.py vào thư mục backend/.")
        return False

    # 2. Kiểm tra bộ trọng số bắt buộc trong backend/models/
    missing_models = [f for f in REQUIRED_MODEL_FILES if not (MODELS_DIR / f).exists()]
    has_ft = (MODELS_DIR / "ft_vocab_300d.pkl").exists() or (MODELS_DIR / "cc.vi.300.bin").exists()
    if not has_ft:
        missing_models.append("ft_vocab_300d.pkl (hoặc cc.vi.300.bin)")

    if missing_models:
        print(f"[LỖI] Thiếu tệp mô hình bắt buộc trong '{MODELS_DIR}':")
        for f in missing_models:
            print(f"   - {f}")
        return False

    # 3. Kiểm tra tệp đối chiếu tùy chọn (không chặn khởi động)
    missing_optional = [f for f in OPTIONAL_MODEL_FILES if not (MODELS_DIR / f).exists()]
    if missing_optional:
        for f in missing_optional:
            print(f"[INFO] Chưa có '{MODELS_DIR / f}' — luồng chính vẫn chạy, /api/compare sẽ dùng chế độ dự phòng/báo thiếu file.")
    else:
        print(f"[OK] Đã phát hiện '{MODELS_DIR / 'compare_models.pkl'}' (nhớ restart nếu vừa ghi đè file).")

    print("[OK] Đã tìm thấy đầy đủ mã nguồn backend & bộ trọng số chính.")

    # 4. Nạp trực tiếp database.py và kiểm tra kết nối SQL Server
    db_path = BACKEND_DIR / "database.py"
    try:
        spec = importlib.util.spec_from_file_location("database", db_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Không thể tạo spec cho {db_path}")

        db_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(db_module)

        with db_module.get_connection() as conn:
            pass
        print("[OK] Kết nối SQL Server (DbSocialEngineering) thành công.")
    except Exception as e:
        print(f"[CẢNH BÁO] Chưa kết nối được SQL Server: {e}")
        print("-> Hãy kiểm tra cấu hình trong backend/database.py hoặc chạy init_db.sql trên SSMS.")
        return False

    return True


def wait_for_server_and_open_browser(timeout_sec: int = 120) -> None:
    """Chờ backend FastAPI nạp xong mô hình & SQL Server (/api/health == 200) rồi mới mở trình duyệt."""
    print("[INFO] Đang chờ máy chủ nạp xong mô hình AI và dữ liệu...")
    start = time.time()
    while time.time() - start < timeout_sec:
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=2) as resp:
                if resp.status == 200:
                    print(f"[READY] Dữ liệu & mô hình đã nạp xong! Đang mở giao diện Web tại: {URL}")
                    webbrowser.open(URL)
                    return
        except Exception:
            time.sleep(0.5)
    print(f"[CẢNH BÁO] Hết thời gian chờ ({timeout_sec}s), hãy tự mở trình duyệt tại: {URL}")


def main() -> None:
    if not check_environment():
        sys.exit(1)

    reload_dirs = [str(BACKEND_DIR)]
    if FRONTEND_DIR.exists():
        reload_dirs.append(str(FRONTEND_DIR))

    # Chỉ khởi chạy luồng chờ mở trình duyệt ở tiến trình chính
    is_reloader_child = os.getenv("UVICORN_RELOADER_CHILD") == "1"
    if AUTO_OPEN_BROWSER and (not ENABLE_RELOAD or not is_reloader_child):
        watcher = threading.Thread(target=wait_for_server_and_open_browser, daemon=True)
        watcher.start()

    print(f"[INFO] Server FastAPI đang khởi động tại {URL} (API Docs: {URL}/docs)")
    print("[INFO] Nhấn Ctrl + C trong Terminal để dừng hệ thống.\n")

    uvicorn.run(
        "app:app",
        app_dir=str(BACKEND_DIR),
        host=HOST,
        port=PORT,
        reload=ENABLE_RELOAD,
        reload_dirs=reload_dirs if ENABLE_RELOAD else None,
    )


if __name__ == "__main__":
    main()
