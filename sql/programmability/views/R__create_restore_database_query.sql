CREATE OR ALTER View [dbo].[vw_create_restore_database_query]
AS
WITH 
-- 1. Tìm bản FULL mới nhất của TỪNG Filegroup (Trừ LOG)
Latest_Full AS (
    SELECT file_group, MAX(created_time) AS max_full_time
    FROM [dbo].[backup_table]
    WHERE backup_type = 'FULL' AND file_group <> 'LOG'
    GROUP BY file_group
),

-- 2. Tìm bản DIFF mới nhất của TỪNG Filegroup (Nếu có, và phải sinh ra SAU bản FULL)
Latest_Diff AS (
    SELECT d.file_group, MAX(d.created_time) AS max_diff_time
    FROM [dbo].[backup_table] d
    JOIN Latest_Full f ON d.file_group = f.file_group
    WHERE d.backup_type = 'DIFF' AND d.created_time >= f.max_full_time
    GROUP BY d.file_group
),

-- 3. MỚI: Tính thời điểm "Hiệu lực" (Trạng thái LSN hiện tại) của TỪNG Filegroup sau khi nạp Full/Diff
Effective_Restore_Points AS (
    SELECT 
        f.file_group,
        -- Nếu có DIFF thì Trạng thái DB nằm ở DIFF, nếu không có thì nằm ở FULL
        COALESCE(d.max_diff_time, f.max_full_time) AS effective_time 
    FROM Latest_Full f
    LEFT JOIN Latest_Diff d ON f.file_group = d.file_group
),

-- 4. Tìm điểm bắt đầu nhặt LOG an toàn tuyệt đối
Log_Start_Time AS (
    SELECT MIN(effective_time) AS log_min_time FROM Effective_Restore_Points
),
-- 5. Bóc tách từng loại lệnh và gán Trọng số sắp xếp (sort_order)
Script_Lines AS (
    -- 5.1. Ưu tiên 1: PRIMARY FULL (Bắt buộc chạy đầu tiên & CÓ từ khóa PARTIAL)
    SELECT 
        1 AS sort_order, 
        created_time,
        CONCAT(N'RESTORE DATABASE [', DB_NAME(), N'] FROM DISK = ''', b.file_path, N''' WITH PARTIAL, NORECOVERY, REPLACE;') AS cmd
    FROM [dbo].[backup_table] b
    JOIN Latest_Full f ON b.file_group = f.file_group AND b.created_time = f.max_full_time
    WHERE b.file_group = 'PRIMARY' AND b.backup_type = 'FULL'

    UNION ALL

    -- 5.2. Ưu tiên 2: CÁC FILEGROUP FULL KHÁC (Chạy sau PRIMARY)
    SELECT 
        2 AS sort_order, 
        created_time,
        CONCAT(N'RESTORE DATABASE [', DB_NAME(), N'] FROM DISK = ''', b.file_path, N''' WITH NORECOVERY;') AS cmd
    FROM [dbo].[backup_table] b
    JOIN Latest_Full f ON b.file_group = f.file_group AND b.created_time = f.max_full_time
    WHERE b.file_group <> 'PRIMARY' AND b.backup_type = 'FULL'

    UNION ALL

    -- 5.3. Ưu tiên 3: DIFF CỦA CÁC FILEGROUP (Nếu có)
    SELECT 
        3 AS sort_order, 
        created_time,
        CONCAT(N'RESTORE DATABASE [', DB_NAME(), N'] FROM DISK = ''', b.file_path, N''' WITH NORECOVERY;') AS cmd
    FROM [dbo].[backup_table] b
    JOIN Latest_Diff d ON b.file_group = d.file_group AND b.created_time = d.max_diff_time
    WHERE b.backup_type = 'DIFF'

    UNION ALL

    -- 5.4. Ưu tiên 4: CHUỖI TRANSACTIONS LOG
	SELECT 
        4 AS sort_order, 
        created_time,
        CONCAT(N'RESTORE LOG [', DB_NAME(), N'] FROM DISK = ''', b.file_path, N''' WITH NORECOVERY;') AS cmd
    FROM [dbo].[backup_table] b
    CROSS JOIN Log_Start_Time s
    WHERE b.backup_type = 'LOG' AND b.file_group = 'LOG' 
      AND b.created_time >= s.log_min_time -- Lọc log từ mốc an toàn
)

-- 6. Nối chuỗi lại theo đúng Trọng số (sort_order) và Dòng thời gian (created_time)
SELECT STRING_AGG(cmd, CHAR(10)) WITHIN GROUP (ORDER BY sort_order ASC, created_time ASC) AS query
FROM Script_Lines;
