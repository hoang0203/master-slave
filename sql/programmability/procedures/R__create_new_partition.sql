CREATE OR ALTER PROCEDURE dbo.sp_create_new_partition
    @BasePath NVARCHAR(255),
    @Year NVARCHAR(4),
    @SizeMB NVARCHAR(10) = '10',       -- Nhận vào chuỗi số (Ví dụ: '10')
    @GrowthMB NVARCHAR(10) = '10'      -- Nhận vào chuỗi số (Ví dụ: '10')
AS
BEGIN
    SET NOCOUNT ON;
    
    -- Khởi tạo tên Filegroup và Data file từ biến @Year
    DECLARE @FGName NVARCHAR(50) = 'FG_' + @Year;
    DECLARE @FileName NVARCHAR(50) = 'Data_' + @Year;
    
    -- Xử lý an toàn: Đảm bảo đường dẫn base luôn kết thúc bằng dấu '/'
    IF RIGHT(@BasePath, 1) <> '/' AND RIGHT(@BasePath, 1) <> '\'
    BEGIN
        SET @BasePath = @BasePath + '/';
    END

    -- Đường dẫn file hoàn chỉnh động
    DECLARE @FilePath NVARCHAR(255) = @BasePath + @FileName + '.ndf';
    DECLARE @SplitDate DATE = @Year + '-01-01';
    
    DECLARE @SQL NVARCHAR(MAX);

    -- Kiểm tra xem Filegroup đã tồn tại chưa để tránh lỗi
    IF NOT EXISTS (SELECT 1 FROM sys.filegroups WHERE name = @FGName)
    BEGIN
        -- 1. Tạo Filegroup mới
        SET @SQL = 'ALTER DATABASE [' + DB_NAME() + '] ADD FILEGROUP ' + @FGName + ';';
        EXEC sp_executesql @SQL;
        PRINT '✅ Created Filegroup: ' + @FGName;

        -- 2. Thêm Data File vào Filegroup (Nối chuỗi trực tiếp biến chuỗi @SizeMB và @GrowthMB)
        SET @SQL = 'ALTER DATABASE [' + DB_NAME() + '] ADD FILE (NAME = N''' + @FileName + ''', FILENAME = N''' + @FilePath + ''', SIZE = ' + @SizeMB + 'MB, FILEGROWTH = ' + @GrowthMB + 'MB) TO FILEGROUP ' + @FGName + ';';
        EXEC sp_executesql @SQL;
        PRINT '✅ Added file ' + @FileName + ' (' + @SizeMB + 'MB) to ' + @FGName;
        
        -- 3. Chỉ định Filegroup tiếp theo cho Partition Scheme
        SET @SQL = 'ALTER PARTITION SCHEME PS_YearlyTransaction NEXT USED ' + @FGName + ';';
        EXEC sp_executesql @SQL;
        PRINT '✅ Set NEXT USED for PS_YearlyTransaction to ' + @FGName;

        -- 4. Cắt Partition Function (Split Range)
        SET @SQL = 'ALTER PARTITION FUNCTION PF_YearlyTransaction() SPLIT RANGE (''' + CONVERT(NVARCHAR(10), @SplitDate, 120) + ''');';
        EXEC sp_executesql @SQL;
        PRINT '✅ Split PF_YearlyTransaction at ' + CONVERT(NVARCHAR(10), @SplitDate, 120);
    END

END
GO