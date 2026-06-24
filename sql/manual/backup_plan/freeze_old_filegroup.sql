USE master;
GO
-- 1. Chuyển đổi trạng thái Filegroup cũ sang Read-Only để bảo vệ dữ liệu vĩnh viễn
ALTER DATABASE master_slave_demo MODIFY FILEGROUP FG_2024 READ_ONLY;
GO
-- 2. Thực hiện Backup riêng độc lập Filegroup này để mang cất giữ lưu trữ bảo mật (Cold Backup Archive)
BACKUP DATABASE master_slave_demo FILEGROUP = 'FG_2024' 
TO DISK = N'/var/opt/mssql/shared/Archive_Freeze_FG_2024.bak' 
WITH FORMAT, INIT, COMPRESSION, STATS = 10;
GO