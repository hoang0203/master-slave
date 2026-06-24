-- Tham gia vào cụm Availability Group
ALTER AVAILABILITY GROUP [{{ CLUSTER_NAME }}] JOIN WITH (CLUSTER_TYPE = NONE);  
GO  
-- Cấp quyền tối cao cho phép cụm tự động tạo DB cấu trúc tương ứng từ xa sang
ALTER AVAILABILITY GROUP [{{ CLUSTER_NAME }}] GRANT CREATE ANY DATABASE;  
GO