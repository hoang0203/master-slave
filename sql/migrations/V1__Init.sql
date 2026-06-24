-- 2. Tạo 3 Filegroups cho 3 năm
ALTER DATABASE master_slave_demo ADD FILEGROUP FG_2024;
ALTER DATABASE master_slave_demo ADD FILEGROUP FG_2025;
ALTER DATABASE master_slave_demo ADD FILEGROUP FG_2026;
GO

-- 3. Gắn Data Files vào từng Filegroup (Đường dẫn Linux trong Container)
ALTER DATABASE master_slave_demo ADD FILE (NAME = N'Data_2024', FILENAME = N'/var/opt/mssql/data/Data_2024.ndf', SIZE = 10MB, FILEGROWTH = 10MB) TO FILEGROUP FG_2024;
ALTER DATABASE master_slave_demo ADD FILE (NAME = N'Data_2025', FILENAME = N'/var/opt/mssql/data/Data_2025.ndf', SIZE = 10MB, FILEGROWTH = 10MB) TO FILEGROUP FG_2025;
ALTER DATABASE master_slave_demo ADD FILE (NAME = N'Data_2026', FILENAME = N'/var/opt/mssql/data/Data_2026.ndf', SIZE = 10MB, FILEGROWTH = 10MB) TO FILEGROUP FG_2026;
GO

-- 4. Tạo Partition Function (Cắt mốc năm)
CREATE PARTITION FUNCTION PF_YearlyTransaction (DATE) 
AS RANGE RIGHT FOR VALUES ('2025-01-01', '2026-01-01');
GO

-- 5. Tạo Partition Scheme (Ánh xạ Function vào Filegroup)
CREATE PARTITION SCHEME PS_YearlyTransaction 
AS PARTITION PF_YearlyTransaction TO (FG_2024, FG_2025, FG_2026);
GO

-- 6. Tạo 2 Bảng Dimension (Mặc định nằm ở PRIMARY)
CREATE TABLE dim_customer (
    customer_id INT IDENTITY(1,1) PRIMARY KEY,
    customer_name NVARCHAR(100),
    created_at DATETIME DEFAULT GETDATE()
) ON [PRIMARY];

CREATE TABLE dim_employee (
    employee_id INT IDENTITY(1,1) PRIMARY KEY,
    employee_name NVARCHAR(100),
    department NVARCHAR(50)
) ON [PRIMARY];

-- 7. Tạo Bảng Fact (Chuyển PK thành NONCLUSTERED để nhường chỗ cho CCI)
CREATE TABLE fact_transaction (
    transaction_id BIGINT IDENTITY(1,1),
    customer_id INT,
    employee_id INT,
    amount DECIMAL(18,2),
    transaction_date DATE NOT NULL,
    -- Ép PK thành NONCLUSTERED và định tuyến nó nằm trên Partition Scheme
    CONSTRAINT PK_fact_transaction PRIMARY KEY NONCLUSTERED (transaction_id, transaction_date)
) ON PS_YearlyTransaction(transaction_date);
GO

-- 7.5 Tạo Clustered Columnstore Index (Đại diện cho cấu trúc lưu trữ chính của bảng)
CREATE CLUSTERED COLUMNSTORE INDEX CCI_fact_transaction
ON fact_transaction
ON PS_YearlyTransaction(transaction_date); -- Đồng bộ phân mảnh theo mốc năm luôn
GO

-- 8. Insert Mock Data
INSERT INTO dim_customer (customer_name) VALUES ('Nguyen Van A'), ('Tran Thi B');
INSERT INTO dim_employee (employee_name, department) VALUES ('Le Van C', 'Sales'), ('Pham Thi D', 'Marketing');

INSERT INTO fact_transaction (customer_id, employee_id, amount, transaction_date) VALUES 
(1, 1, 1500.00, '2024-05-15'), -- Sẽ chạy vào FG_2024
(2, 2, 2200.00, '2025-08-20'), -- Sẽ chạy vào FG_2025
(1, 2, 3100.00, '2026-02-10'); -- Sẽ chạy vào FG_2026
GO

ALTER DATABASE [master_slave_demo] MODIFY FILEGROUP FG_2024 READ_ONLY;
GO

ALTER DATABASE [master_slave_demo] MODIFY FILEGROUP FG_2025 READ_ONLY;
GO