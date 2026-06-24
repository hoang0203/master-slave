BACKUP DATABASE master_slave_demo 
TO DISK = N'/var/opt/mssql/shared/Full_master_slave_demo.bak' 
WITH FORMAT, INIT, COMPRESSION, STATS = 10;