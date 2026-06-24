DECLARE @LogFileName NVARCHAR(500);
SET @LogFileName = N'/var/opt/mssql/shared/TLog_' + FORMAT(GETDATE(), 'yyyyMMdd_HHmm') + '.trn';

BACKUP LOG master_slave_demo TO DISK = @LogFileName WITH COMPRESSION, STATS = 10;