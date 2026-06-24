-- 1. Tạo Database
CREATE DATABASE {{ DB_NAME }};
GO

-- =========================================================================
-- ĐOẠN BỔ SUNG BẮT BUỘC ĐỂ DATABASE ĐƯỢC PHÉP ĐƯA VÀO ALWAYS ON
-- =========================================================================

-- Ép sang chế độ Full Recovery
ALTER DATABASE {{ DB_NAME }} SET RECOVERY FULL;
GO

-- Phải có ít nhất 1 bản backup trước khi cấu hình Availability Group
BACKUP DATABASE {{ DB_NAME }} 
TO DISK = N'{{ DOCKER_SHARE_PATH }}/Init_{{ DB_NAME }}.bak' 
WITH FORMAT, INIT, STATS = 10;
GO