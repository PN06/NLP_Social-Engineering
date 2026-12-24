-- ==============================================================================
-- TỆP KHỞI TẠO CƠ SỞ DỮ LIỆU: DbSocialEngineering
-- Hỗ trợ lưu dấu vết vĩnh viễn (Soft Delete) & gán IP cố định cho từng văn bản
-- ==============================================================================

-- 1. Tạo Database nếu chưa tồn tại
IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = N'DbSocialEngineering')
BEGIN
    CREATE DATABASE DbSocialEngineering;
END
GO

USE DbSocialEngineering;
GO

-- 2. Bảng Master: Lưu dấu vết toàn bộ văn bản từng sử dụng
IF OBJECT_ID(N'dbo.LichSuQuet', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.LichSuQuet (
        MaPhien          INT IDENTITY(1,1) PRIMARY KEY,              -- ID lưu trữ cố định tăng +1 (1, 2, 3...)
        DiaChiIP         VARCHAR(45)   NOT NULL DEFAULT '127.0.0.1', -- Địa chỉ IP cố định gắn với văn bản
        CheDoQuet        VARCHAR(20)   NOT NULL,                     -- 'single' | 'batch_list' | 'document'
        NoiDungGoc       NVARCHAR(MAX) NOT NULL,                     -- Văn bản gốc hoặc danh sách câu quét
        KetLuanChung     VARCHAR(30)   NOT NULL,                     -- 'Social_Engineering' | 'Normal' | 'KhongXacDinh'
        DiemRuiRoCaoNhat FLOAT         NOT NULL DEFAULT 0,           -- Điểm rủi ro cao nhất (0.0 -> 1.0)
        ToHopDacTrung    NVARCHAR(50)  NULL,                         -- Tổ hợp nhóm kích hoạt, VD: '{1, 3}' hoặc '∅'
        ThoiGianXuLyMs   FLOAT         NULL,                         -- Thời gian suy luận AI (ms)
        ThoiGianQuet     DATETIME2     NOT NULL DEFAULT SYSDATETIME(),
        DaXoa            BIT           NOT NULL DEFAULT 0,           -- 0: Đang hiện ngoài danh sách | 1: Đã xóa khỏi danh sách (vẫn lưu dấu vết)
        ThoiGianXoa      DATETIME2     NULL,

        CONSTRAINT CK_LichSuQuet_CheDo CHECK (CheDoQuet IN ('single', 'batch_list', 'document')),
        CONSTRAINT CK_LichSuQuet_KetLuan CHECK (KetLuanChung IN ('Social_Engineering', 'Normal', 'KhongXacDinh'))
    );
END
ELSE
BEGIN
    -- Tự động nâng cấp nếu bảng đã tồn tại từ phiên bản trước
    IF COL_LENGTH(N'dbo.LichSuQuet', N'DiaChiIP') IS NULL
        ALTER TABLE dbo.LichSuQuet ADD DiaChiIP VARCHAR(45) NOT NULL CONSTRAINT DF_LichSuQuet_IP DEFAULT '127.0.0.1';

    IF COL_LENGTH(N'dbo.LichSuQuet', N'DaXoa') IS NULL
        ALTER TABLE dbo.LichSuQuet ADD DaXoa BIT NOT NULL CONSTRAINT DF_LichSuQuet_DaXoa DEFAULT 0;

    IF COL_LENGTH(N'dbo.LichSuQuet', N'ThoiGianXoa') IS NULL
        ALTER TABLE dbo.LichSuQuet ADD ThoiGianXoa DATETIME2 NULL;
END
GO

-- 3. Bảng Detail: Lưu kết quả phân tích chi tiết từng câu trong phiên quét
IF OBJECT_ID(N'dbo.ChiTietCauQuet', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ChiTietCauQuet (
        MaChiTiet        INT IDENTITY(1,1) PRIMARY KEY,
        MaPhien          INT           NOT NULL,
        ThuTuCau         INT           NOT NULL,
        NoiDungCau       NVARCHAR(MAX) NOT NULL,
        NhanDuDoan       VARCHAR(30)   NOT NULL,                     -- 'Social_Engineering' | 'Normal' | 'KhongXacDinh'
        DiemRuiRo        FLOAT         NOT NULL DEFAULT 0,
        ToHopNhom        NVARCHAR(50)  NULL,                         -- Một trong 15 tổ hợp con của {1, 2, 3, 4} hoặc '∅'
        PhanBoNhom       NVARCHAR(100) NULL,                         -- 'Dính đơn nhóm' | 'Dính đồng đều...' | 'Bên nhiều bên ít'
        DonBayTamLyJSON  NVARCHAR(MAX) NULL,                         -- Mảng JSON các đòn bẩy tâm lý (16 yếu tố) kích hoạt
        LyDo             NVARCHAR(500) NULL,

        CONSTRAINT FK_ChiTiet_LichSu FOREIGN KEY (MaPhien)
            REFERENCES dbo.LichSuQuet(MaPhien)
            ON DELETE CASCADE
    );
END
GO

-- 4. Tạo chỉ mục (Index) tối ưu truy vấn danh sách hiển thị, dấu vết và chi tiết câu quét
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_LichSuQuet_Active' AND object_id = OBJECT_ID(N'dbo.LichSuQuet'))
BEGIN
    CREATE INDEX IX_LichSuQuet_Active ON dbo.LichSuQuet(DaXoa, MaPhien ASC);
END
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_ChiTietCauQuet_MaPhien' AND object_id = OBJECT_ID(N'dbo.ChiTietCauQuet'))
BEGIN
    CREATE INDEX IX_ChiTietCauQuet_MaPhien ON dbo.ChiTietCauQuet(MaPhien);
END
GO

PRINT N'Đã khởi tạo / cập nhật thành công cơ sở dữ liệu DbSocialEngineering (LichSuQuet & ChiTietCauQuet)!';
GO