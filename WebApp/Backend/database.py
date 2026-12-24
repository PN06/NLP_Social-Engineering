import json
import pyodbc
from typing import List, Dict, Any, Optional

try:
    import winreg
except ImportError:
    winreg = None


def _detect_odbc_driver() -> str:
    """Tự động nhận diện ODBC Driver SQL Server mới nhất đã cài trên máy."""
    installed = pyodbc.drivers()
    preferred = [
        "ODBC Driver 18 for SQL Server",
        "ODBC Driver 17 for SQL Server",
        "SQL Server Native Client 11.0",
        "SQL Server",
    ]
    for drv in preferred:
        if drv in installed:
            return f"{{{drv}}}"
    return "{ODBC Driver 18 for SQL Server}"


def _discover_sql_servers() -> List[str]:
    """Tự động quét danh sách Instance SQL Server từ Windows Registry."""
    candidates: List[str] = []
    if winreg is not None:
        reg_paths = [
            r"SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL",
            r"SOFTWARE\WOW6432Node\Microsoft\Microsoft SQL Server\Instance Names\SQL",
        ]
        for path in reg_paths:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                    idx = 0
                    while True:
                        try:
                            inst_name, _, _ = winreg.EnumValue(key, idx)
                            idx += 1
                            if inst_name.upper() == "MSSQLSERVER":
                                candidates.extend(["localhost", "."])
                            else:
                                candidates.extend([rf".\{inst_name}", rf"localhost\{inst_name}"])
                        except OSError:
                            break
            except OSError:
                continue

    for fallback in ["localhost", r".\SQLEXPRESS", r".\MSSQLSERVER01", r"(localdb)\MSSQLLocalDB"]:
        if fallback not in candidates:
            candidates.append(fallback)

    seen = set()
    return [s for s in candidates if not (s in seen or seen.add(s))]


SQL_SERVER_CONFIG = {
    "driver": _detect_odbc_driver(),
    "server": None,
    "database": "DbSocialEngineering",
    "trusted_connection": "yes",
}

_SCHEMA_CHECKED = False


def _ensure_audit_columns(conn: pyodbc.Connection) -> None:
    """Tự động bổ sung cột DiaChiIP, DaXoa, ThoiGianXoa nếu bảng cũ chưa có."""
    global _SCHEMA_CHECKED
    if _SCHEMA_CHECKED:
        return

    cursor = conn.cursor()
    cursor.execute(
        """
        IF COL_LENGTH(N'dbo.LichSuQuet', N'DiaChiIP') IS NULL
            ALTER TABLE dbo.LichSuQuet ADD DiaChiIP VARCHAR(45) NOT NULL CONSTRAINT DF_LichSuQuet_IP DEFAULT '127.0.0.1';

        IF COL_LENGTH(N'dbo.LichSuQuet', N'DaXoa') IS NULL
            ALTER TABLE dbo.LichSuQuet ADD DaXoa BIT NOT NULL CONSTRAINT DF_LichSuQuet_DaXoa DEFAULT 0;

        IF COL_LENGTH(N'dbo.LichSuQuet', N'ThoiGianXoa') IS NULL
            ALTER TABLE dbo.LichSuQuet ADD ThoiGianXoa DATETIME2 NULL;
        """
    )
    conn.commit()
    _SCHEMA_CHECKED = True


def get_connection() -> pyodbc.Connection:
    """Tự động kết nối tới DbSocialEngineering trên SQL Server."""
    servers_to_try = (
        [SQL_SERVER_CONFIG["server"]]
        if SQL_SERVER_CONFIG["server"]
        else _discover_sql_servers()
    )

    last_error = None
    for srv in servers_to_try:
        conn_str = (
            f"DRIVER={SQL_SERVER_CONFIG['driver']};"
            f"SERVER={srv};"
            f"DATABASE={SQL_SERVER_CONFIG['database']};"
            f"Trusted_Connection={SQL_SERVER_CONFIG['trusted_connection']};"
            "TrustServerCertificate=yes;"
        )
        try:
            conn = pyodbc.connect(conn_str, timeout=3)
            SQL_SERVER_CONFIG["server"] = srv
            _ensure_audit_columns(conn)
            return conn
        except pyodbc.Error as e:
            err_msg = str(e)
            if "4060" in err_msg or "Cannot open database" in err_msg:
                raise RuntimeError(
                    f"Đã tìm thấy SQL Server tại '{srv}', nhưng chưa có database 'DbSocialEngineering'. "
                    "Hãy mở SSMS và chạy tệp init_db.sql (nhấn F5)!"
                ) from e
            last_error = e

    raise RuntimeError(
        f"Không kết nối được tới bất kỳ SQL Server nào trong danh sách {servers_to_try}. "
        f"Hãy kiểm tra dịch vụ SQL Server trong services.msc. Chi tiết: {last_error}"
    )


def save_scan_history(
    mode: str,
    raw_input: str,
    results: List[Dict[str, Any]],
    elapsed_ms: float,
    client_ip: str = "127.0.0.1",
) -> Dict[str, Any]:
    """Lưu văn bản với MaPhien (tăng +1 cố định) và DiaChiIP cố định."""
    if mode == "document" and results:
        doc_res = results[0]
        ket_luan_chung = doc_res["overall_label"]
        max_risk = float(doc_res["overall_risk_score"])
        to_hop_chung = doc_res["combined_subset"]
        detail_items = doc_res.get("sentences", [])
    elif mode == "batch_list" and results:
        valid_items = [r for r in results if r["label"] != "KhongXacDinh"]
        if not valid_items:
            ket_luan_chung = "KhongXacDinh"
        elif any(r["label"] == "Social_Engineering" for r in valid_items):
            ket_luan_chung = "Social_Engineering"
        else:
            ket_luan_chung = "Normal"

        max_risk = max((float(r["risk_score"]) for r in valid_items), default=0.0)
        union_ids = sorted({
            gid
            for r in valid_items
            for gid in r.get("group_analysis", {}).get("active_subset", [])
        })
        to_hop_chung = "{" + ", ".join(map(str, union_ids)) + "}" if union_ids else "∅"
        detail_items = results
    else:
        first = results[0] if results else {}
        ket_luan_chung = first.get("label", "KhongXacDinh")
        max_risk = float(first.get("risk_score", 0.0))
        to_hop_chung = first.get("group_analysis", {}).get("subset_label", "∅")
        detail_items = results

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO LichSuQuet (
                DiaChiIP, CheDoQuet, NoiDungGoc, KetLuanChung,
                DiemRuiRoCaoNhat, ToHopDacTrung, ThoiGianXuLyMs, DaXoa
            )
            OUTPUT INSERTED.MaPhien
            VALUES (?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (client_ip, mode, raw_input, ket_luan_chung, round(max_risk, 4), to_hop_chung, elapsed_ms),
        )
        ma_phien = int(cursor.fetchone()[0])

        for idx, item in enumerate(detail_items, start=1):
            g_info = item.get("group_analysis", {})
            levers_json = json.dumps(item.get("active_levers", []), ensure_ascii=False)
            cursor.execute(
                """
                INSERT INTO ChiTietCauQuet (
                    MaPhien, ThuTuCau, NoiDungCau, NhanDuDoan, DiemRuiRo,
                    ToHopNhom, PhanBoNhom, DonBayTamLyJSON, LyDo
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ma_phien,
                    idx,
                    item.get("text", ""),
                    item.get("label", "KhongXacDinh"),
                    float(item.get("risk_score", 0.0)),
                    g_info.get("subset_label", "∅"),
                    g_info.get("balance_type", "Không kích hoạt"),
                    levers_json,
                    item.get("reason", ""),
                ),
            )

        cursor.execute("SELECT COUNT(*) FROM LichSuQuet WHERE DaXoa = 0")
        thu_tu_hien_thi = int(cursor.fetchone()[0])

        conn.commit()
        return {
            "ma_phien": ma_phien,
            "thu_tu_hien_thi": thu_tu_hien_thi,
            "dia_chi_ip": client_ip,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_scan_history(limit: int = 100) -> List[Dict[str, Any]]:
    """
    Lấy danh sách hiển thị bên ngoài (DaXoa = 0):
    - ThuTuHienThi: luôn đánh số liên tục 1, 2, 3... (xóa câu 2 thì câu 3 tự lùi xuống 2).
    - MaPhien: ID lưu trữ cố định trong SQL Server (tăng +1 không đổi).
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT TOP (?)
                ROW_NUMBER() OVER (ORDER BY MaPhien ASC) AS ThuTuHienThi,
                MaPhien,
                DiaChiIP,
                CheDoQuet,
                NoiDungGoc,
                KetLuanChung,
                DiemRuiRoCaoNhat,
                ToHopDacTrung,
                ThoiGianXuLyMs,
                FORMAT(ThoiGianQuet, 'yyyy-MM-dd HH:mm:ss') AS ThoiGianQuet
            FROM LichSuQuet
            WHERE DaXoa = 0
            ORDER BY MaPhien ASC
            """,
            (limit,),
        )
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_audit_trail(limit: int = 200) -> List[Dict[str, Any]]:
    """Lấy toàn bộ dấu vết văn bản đã từng dùng (bao gồm cả các mục đã xóa khỏi danh sách)."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT TOP (?)
                MaPhien,
                DiaChiIP,
                CheDoQuet,
                NoiDungGoc,
                KetLuanChung,
                DiemRuiRoCaoNhat,
                ToHopDacTrung,
                FORMAT(ThoiGianQuet, 'yyyy-MM-dd HH:mm:ss') AS ThoiGianQuet,
                DaXoa,
                FORMAT(ThoiGianXoa, 'yyyy-MM-dd HH:mm:ss') AS ThoiGianXoa
            FROM LichSuQuet
            ORDER BY MaPhien ASC
            """,
            (limit,),
        )
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_scan_detail(ma_phien: int) -> Optional[Dict[str, Any]]:
    """Truy vấn chi tiết một phiên quét theo ID lưu trữ cố định MaPhien (kể cả đã xóa khỏi danh sách ngoài)."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT
                MaPhien, DiaChiIP, CheDoQuet, NoiDungGoc, KetLuanChung,
                DiemRuiRoCaoNhat, ToHopDacTrung, ThoiGianXuLyMs, DaXoa,
                FORMAT(ThoiGianQuet, 'yyyy-MM-dd HH:mm:ss') AS ThoiGianQuet,
                FORMAT(ThoiGianXoa, 'yyyy-MM-dd HH:mm:ss') AS ThoiGianXoa
            FROM LichSuQuet
            WHERE MaPhien = ?
            """,
            (ma_phien,),
        )
        master_row = cursor.fetchone()
        if not master_row:
            return None

        master_cols = [col[0] for col in cursor.description]
        master_data = dict(zip(master_cols, master_row))

        cursor.execute(
            """
            SELECT
                MaChiTiet, ThuTuCau, NoiDungCau, NhanDuDoan, DiemRuiRo,
                ToHopNhom, PhanBoNhom, DonBayTamLyJSON, LyDo
            FROM ChiTietCauQuet
            WHERE MaPhien = ?
            ORDER BY ThuTuCau ASC
            """,
            (ma_phien,),
        )
        detail_cols = [col[0] for col in cursor.description]
        details = []
        for row in cursor.fetchall():
            item = dict(zip(detail_cols, row))
            item["DonBayTamLy"] = json.loads(item.pop("DonBayTamLyJSON") or "[]")
            details.append(item)

        master_data["chi_tiet"] = details
        return master_data
    finally:
        conn.close()


def delete_scan_history(ma_phien: int) -> bool:
    """
    Xóa mềm (Soft Delete): Ẩn khỏi danh sách ngoài nhưng giữ nguyên dấu vết
    và không làm thay đổi quy luật tăng +1 của MaPhien trong SQL Server.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE LichSuQuet
            SET DaXoa = 1, ThoiGianXoa = SYSDATETIME()
            WHERE MaPhien = ? AND DaXoa = 0
            """,
            (ma_phien,),
        )
        updated = cursor.rowcount > 0
        conn.commit()
        return updated
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def hard_delete_audit_item(ma_phien: int) -> bool:
    """
    Xóa cứng (Hard Delete - chỉ dành cho Admin):
    Xóa vĩnh viễn 1 phiên lưu trữ khỏi ChiTietCauQuet và LichSuQuet.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM ChiTietCauQuet WHERE MaPhien = ?", (ma_phien,))
        cursor.execute("DELETE FROM LichSuQuet WHERE MaPhien = ?", (ma_phien,))
        deleted = cursor.rowcount > 0
        conn.commit()
        return deleted
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def hard_delete_all_audit() -> int:
    """
    Xóa cứng toàn bộ (Hard Delete All - chỉ dành cho Admin):
    Xóa vĩnh viễn toàn bộ dữ liệu trong ChiTietCauQuet và LichSuQuet.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM ChiTietCauQuet")
        cursor.execute("DELETE FROM LichSuQuet")
        deleted_count = int(cursor.rowcount or 0)
        conn.commit()
        return deleted_count
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_dashboard_stats() -> Dict[str, Any]:
    """Thống kê cả số phiên đang hiển thị lẫn tổng dấu vết lưu trữ trong CSDL."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT
                SUM(CASE WHEN DaXoa = 0 THEN 1 ELSE 0 END) AS TongDangHienThi,
                SUM(CASE WHEN DaXoa = 0 AND KetLuanChung = 'Social_Engineering' THEN 1 ELSE 0 END) AS SoPhienLuaDao,
                SUM(CASE WHEN DaXoa = 0 AND KetLuanChung = 'Normal' THEN 1 ELSE 0 END) AS SoPhienAnToan,
                SUM(CASE WHEN DaXoa = 0 AND KetLuanChung = 'KhongXacDinh' THEN 1 ELSE 0 END) AS SoPhienKhongXacDinh,
                COUNT(*) AS TongDauVetLuuTru
            FROM LichSuQuet
            """
        )
        row = cursor.fetchone()
        return {
            "tong_phien_quet": int(row[0] or 0),
            "so_phien_lua_dao": int(row[1] or 0),
            "so_phien_an_toan": int(row[2] or 0),
            "so_phien_khong_xac_dinh": int(row[3] or 0),
            "tong_dau_vet_luu_tru": int(row[4] or 0),
        }
    finally:
        conn.close()
