BACKUP DATABASE master_slave_demo 
TO DISK = N'/var/opt/mssql/shared/Diff_master_slave_demo.bak' 
WITH DIFFERENTIAL, INIT, COMPRESSION, STATS = 10;