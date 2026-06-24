CREATE OR ALTER PROCEDURE dbo.sp_backup_database
    @FileGroupName NVARCHAR(255) = NULL,    -- 'PRIMARY', 'FG_2026', hoặc NULL
    @BackupType NVARCHAR(10),               -- 'FULL', 'DIFF', 'LOG'
    @BasePath NVARCHAR(1000),               -- Thư mục mount từ Docker
	@IsLog NVARCHAR(1)				        -- 0 là true, 1 là false
AS
BEGIN
    SET NOCOUNT ON;

    -- Tự động lấy tên Database chứa Stored Procedure này
    DECLARE @DBName NVARCHAR(128) = DB_NAME();
    
    DECLARE @Timestamp NVARCHAR(20);
    DECLARE @FileName NVARCHAR(255);
    DECLARE @FullPath NVARCHAR(2000);
    DECLARE @Sql NVARCHAR(MAX);
    DECLARE @Ext NVARCHAR(5) = CASE WHEN @BackupType = 'LOG' THEN '.trn' ELSE '.bak' END;

    -- Sinh Timestamp format: YYYYMMDD_HHMMSS
    SET @Timestamp = FORMAT(GETDATE(), 'yyyyMMdd_HHmmssfff');

    -- Xây dựng tên file (Ví dụ: master_slave_demo_FG_2026_FULL_20260622_231500.bak)
    SET @FileName = @DBName + '_' 
                  + CASE WHEN @FileGroupName IS NOT NULL AND @BackupType <> 'LOG' THEN @FileGroupName + '_' ELSE '' END
                  + @BackupType + '_' 
                  + @Timestamp + @Ext;

    SET @FullPath = @BasePath + '/' + @FileName;

    -- Xây dựng câu lệnh Dynamic SQL
    IF @BackupType = 'LOG'
    BEGIN
        SET @Sql = 'BACKUP LOG [' + @DBName + '] TO DISK = ''' + @FullPath + ''' WITH COMPRESSION, STATS = 10;';
    END
    ELSE
    BEGIN
        SET @Sql = 'BACKUP DATABASE [' + @DBName + '] ';

        IF @FileGroupName IS NOT NULL
        BEGIN
            SET @Sql = @Sql + 'FILEGROUP = ''' + @FileGroupName + ''' ';
        END

        SET @Sql = @Sql + 'TO DISK = ''' + @FullPath + ''' WITH COMPRESSION, STATS = 10';

        IF @BackupType = 'DIFF'
            SET @Sql = @Sql + ', DIFFERENTIAL';
        
        -- Giữ lại cờ COPY_ONLY nếu đang chạy trên Secondary để không làm đứt Log Chain
        IF SERVERPROPERTY('IsHadrEnabled') = 1 AND sys.fn_hadr_is_primary_replica(@DBName) = 0
        BEGIN
            SET @Sql = @Sql + ', COPY_ONLY';
        END
    END

    -- Thực thi
    EXEC sp_executesql @Sql;
    IF @IsLog = '0'
    BEGIN
	    select replace(@Timestamp,'_','') as created_time
            , CASE 
                WHEN @FileGroupName IS NOT NULL AND @BackupType <> 'LOG' 
                THEN @FileGroupName ELSE 'LOG' 
            END as file_group
            , @FileName as backup_name
            , @FullPath as file_path
            , @BackupType as backup_type
    END
END;
GO