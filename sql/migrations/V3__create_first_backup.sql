BEGIN
    DECLARE @DBName NVARCHAR(128) = DB_NAME();
    DECLARE @Timestamp NVARCHAR(20);
    DECLARE @FileName NVARCHAR(255);
    DECLARE @FullPath NVARCHAR(2000);
    DECLARE @Sql NVARCHAR(MAX);
    SET @Timestamp = FORMAT(GETDATE(), 'yyyyMMdd_HHmmssfff');
        -- Xây dựng tên file (Ví dụ: master_slave_demo_FG_2026_FULL_20260622_231500.bak)
    SET @FileName = @DBName 
                    + '_FG_2024_FULL_' 
                    + @Timestamp + '.bak';
    SET @FullPath = N'/var/opt/mssql/shared/backup/' + @FileName;

    BACKUP DATABASE [master_slave_demo] FILEGROUP = 'FG_2024'
    TO DISK = @FullPath
    WITH FORMAT, COMPRESSION, STATS = 10;

    INSERT INTO dbo.backup_table (created_time, file_group, backup_name, file_path, backup_type)
    VALUES (CAST(replace(@Timestamp,'_','') AS BIGINT), 'FG_2024',@FileName,@FullPath,'FULL')
END
GO

BEGIN
    DECLARE @DBName NVARCHAR(128) = DB_NAME();
    DECLARE @Timestamp NVARCHAR(20);
    DECLARE @FileName NVARCHAR(255);
    DECLARE @FullPath NVARCHAR(2000);
    DECLARE @Sql NVARCHAR(MAX);
    SET @Timestamp = FORMAT(GETDATE(), 'yyyyMMdd_HHmmssfff');
        -- Xây dựng tên file (Ví dụ: master_slave_demo_FG_2026_FULL_20260622_231500.bak)
    SET @FileName = @DBName 
                    + '_FG_2025_FULL_' 
                    + @Timestamp + '.bak';
    SET @FullPath = N'/var/opt/mssql/shared/backup/' + @FileName;
    
    BACKUP DATABASE [master_slave_demo] FILEGROUP = 'FG_2025'
    TO DISK = @FullPath
    WITH FORMAT, COMPRESSION, STATS = 10;

    INSERT INTO dbo.backup_table (created_time, file_group, backup_name, file_path, backup_type)
    VALUES (CAST(replace(@Timestamp,'_','') AS BIGINT), 'FG_2025',@FileName,@FullPath,'FULL')
END
GO

BEGIN
    DECLARE @DBName NVARCHAR(128) = DB_NAME();
    DECLARE @Timestamp NVARCHAR(20);
    DECLARE @FileName NVARCHAR(255);
    DECLARE @FullPath NVARCHAR(2000);
    DECLARE @Sql NVARCHAR(MAX);
    SET @Timestamp = FORMAT(GETDATE(), 'yyyyMMdd_HHmmssfff');
        -- Xây dựng tên file (Ví dụ: master_slave_demo_FG_2026_FULL_20260622_231500.bak)
    SET @FileName = @DBName 
                    + '_FG_2026_FULL_' 
                    + @Timestamp + '.bak';
    SET @FullPath = N'/var/opt/mssql/shared/backup/' + @FileName;
    
    BACKUP DATABASE [master_slave_demo] FILEGROUP = 'FG_2026'
    TO DISK = @FullPath
    WITH FORMAT, COMPRESSION, STATS = 10;

    INSERT INTO dbo.backup_table (created_time, file_group, backup_name, file_path, backup_type)
    VALUES (CAST(replace(@Timestamp,'_','') AS BIGINT), 'FG_2026',@FileName,@FullPath,'FULL')
END
GO

BEGIN
    DECLARE @DBName NVARCHAR(128) = DB_NAME();
    DECLARE @Timestamp NVARCHAR(20);
    DECLARE @FileName NVARCHAR(255);
    DECLARE @FullPath NVARCHAR(2000);
    DECLARE @Sql NVARCHAR(MAX);
    SET @Timestamp = FORMAT(GETDATE(), 'yyyyMMdd_HHmmssfff');
        -- Xây dựng tên file (Ví dụ: master_slave_demo_FG_2026_FULL_20260622_231500.bak)
    SET @FileName = @DBName 
                    + '_PRIMARY_FULL_' 
                    + @Timestamp + '.bak';
    SET @FullPath = N'/var/opt/mssql/shared/backup/' + @FileName;
    
    BACKUP DATABASE [master_slave_demo] FILEGROUP = 'PRIMARY'
    TO DISK = @FullPath
    WITH FORMAT, COMPRESSION, STATS = 10;

    INSERT INTO dbo.backup_table (created_time, file_group, backup_name, file_path, backup_type)
    VALUES (CAST(replace(@Timestamp,'_','') AS BIGINT), 'PRIMARY',@FileName,@FullPath,'FULL')
END
GO

BEGIN
    DECLARE @DBName NVARCHAR(128) = DB_NAME();
    DECLARE @Timestamp NVARCHAR(20);
    DECLARE @FileName NVARCHAR(255);
    DECLARE @FullPath NVARCHAR(2000);
    DECLARE @Sql NVARCHAR(MAX);
    SET @Timestamp = FORMAT(GETDATE(), 'yyyyMMdd_HHmmssfff');
        -- Xây dựng tên file (Ví dụ: master_slave_demo_FG_2026_FULL_20260622_231500.bak)
    SET @FileName = @DBName 
                    + '_LOG_' 
                    + @Timestamp + '.trn';
    SET @FullPath = N'/var/opt/mssql/shared/backup/' + @FileName;
    BACKUP LOG [master_slave_demo] 
    TO DISK = @FullPath
    WITH FORMAT, COMPRESSION, STATS = 10;

    INSERT INTO dbo.backup_table (created_time, file_group, backup_name, file_path, backup_type)
    VALUES (CAST(replace(@Timestamp,'_','') AS BIGINT), 'LOG',@FileName,@FullPath,'LOG')
END
GO