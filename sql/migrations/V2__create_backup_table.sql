CREATE TABLE dbo.backup_table (
    created_time    BIGINT NOT NULL,
    file_group      NVARCHAR(20) NOT NULL,
    backup_name     NVARCHAR(100),
    file_path       NVARCHAR(max),
    backup_type     NVARCHAR(10),
    CONSTRAINT PK_backup PRIMARY KEY NONCLUSTERED (created_time, backup_type, file_group)
) ON [PRIMARY];