USE master;
GO

-- 1. Ép SQL Server hủy bỏ SMK cũ đang lỗi và tạo lại một Service Master Key mới tinh
ALTER SERVICE MASTER KEY FORCE REGENERATE;
GO

-- 2. Mở khóa Database Master Key (DMK) bằng mật khẩu của bạn
OPEN MASTER KEY DECRYPTION BY PASSWORD = 'SuperStrongPassword1!';
GO

-- 3. Bây giờ mới liên kết DMK vào Service Master Key mới vừa được tái sinh ở bước 1
ALTER MASTER KEY ADD ENCRYPTION BY SERVICE MASTER KEY;
GO