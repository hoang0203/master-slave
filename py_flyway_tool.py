import os
import re
import hashlib
import time


import pyodbc


class PyFlyway:
    def __init__(self, server, database, username, password):
        # Thiết lập kết nối ODBC tới SQL Server
        self.conn_str = (
            f"DRIVER={{ODBC Driver 17 for SQL Server}};"
            f"SERVER={server};DATABASE={database};"
            f"UID={username};PWD={password};TrustServerCertificate=yes;"
        )
        print(self.conn_str)
        self.conn = pyodbc.connect(self.conn_str, autocommit=True)
        self.cursor = self.conn.cursor()
        self.history_table = "pyflyway_schema_history"
        self._ensure_history_table()


    def _ensure_history_table(self):
        """Tạo bảng lịch sử nếu chưa tồn tại"""
        sql = f"""
        IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'pyflyway_schema_history')
        BEGIN
            CREATE TABLE {self.history_table} (
                installed_rank INT IDENTITY(1,1) PRIMARY KEY,
                version VARCHAR(50),
                description VARCHAR(200),
                script VARCHAR(1000) NOT NULL,
                checksum VARCHAR(32) NOT NULL,
                installed_on DATETIME DEFAULT GETDATE(),
                execution_time_ms INT,
                success BIT NOT NULL
            );
        END
        """
        self.cursor.execute(sql)


    def _calculate_checksum(self, file_path):
        """Tính toán mã băm MD5 của nội dung file để phát hiện thay đổi"""
        with open(file_path, 'rb') as f:
            return hashlib.md5(f.read()).hexdigest()


    def _get_applied_migrations(self):
        """Lấy danh sách các file đã chạy thành công"""
        self.cursor.execute(f"SELECT script, checksum FROM {self.history_table} WHERE success = 1")
        return {row.script: row.checksum for row in self.cursor.fetchall()}


    def _execute_and_log(self, file_path, file_name, checksum, version, description, action="INSERT"):
        """Hàm phụ trách việc chạy SQL bằng cách tách Batch qua từ khóa GO"""
        if action == "INSERT":
            print(f"  -> 🚀 Applying: {file_name}...")
            
        start_time = time.time()
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Tách nội dung file thành các batch dựa trên lệnh GO (không phân biệt hoa thường)
            # Dùng regex để đảm bảo tách đúng khi GO đứng riêng một dòng
            batches = re.split(r'^\s*GO\s*$', content, flags=re.MULTILINE | re.IGNORECASE)
            
            for batch in batches:
                clean_batch = batch.strip()
                if clean_batch: # Chỉ thực thi nếu batch không trống
                    self.cursor.execute(clean_batch)
                    while self.cursor.nextset():
                        pass
            exec_time = int((time.time() - start_time) * 1000)
            
            # Ghi lịch sử (Giữ nguyên logic cũ)
            if action == "INSERT":
                query = f"""
                    INSERT INTO {self.history_table} 
                    (version, description, script, checksum, execution_time_ms, success)
                    VALUES (?, ?, ?, ?, ?, 1)
                """
                self.cursor.execute(query, (version, description, file_name, checksum, exec_time))
            elif action == "UPDATE":
                query = f"""
                    UPDATE {self.history_table} 
                    SET checksum = ?, execution_time_ms = ?, installed_on = GETDATE()
                    WHERE script = ?
                """
                self.cursor.execute(query, (checksum, exec_time, file_name))
                
            self.conn.commit()
        except pyodbc.Error as e:
            self.conn.rollback()
            raise Exception(f"❌ SQL Lỗi trong {file_name}:\n{e}")
        
        
    def migrate(self, folder_paths):
        """Thực thi các file SQL (Hỗ trợ Versioned 'V' và Repeatable 'R')"""
        applied_migrations = self._get_applied_migrations()
        versioned_scripts = []
        repeatable_scripts = []
        
        # 1. QUÉT VÀ LỌC FILE
        for folder in folder_paths:
            if not os.path.exists(folder):
                continue
            for file in os.listdir(folder):
                if not file.endswith(".sql"):
                    continue # Bỏ qua các file không phải .sql
                
                file_path = os.path.join(folder, file)
                
                # Phân loại bằng Regex chuẩn Flyway
                v_match = re.match(r"^V([\d\.]+)__(.+)\.sql$", file)
                r_match = re.match(r"^R__(.+)\.sql$", file)

                if v_match:
                    version = v_match.group(1)
                    description = v_match.group(2).replace("_", " ")
                    # Parse version để sort chuẩn (VD: V1.10 phải chạy sau V1.2)
                    version_tuple = tuple(map(int, version.split('.')))
                    versioned_scripts.append((version_tuple, file_path, file, version, description))
                elif r_match:
                    description = r_match.group(1).replace("_", " ")
                    repeatable_scripts.append((file_path, file, description))

        # 2. SẮP XẾP
        versioned_scripts.sort(key=lambda x: x[0])  # Sort theo cụm số version
        repeatable_scripts.sort(key=lambda x: x[1]) # Sort theo tên file Alphabet
        
        # 3. THỰC THI VERSIONED MIGRATIONS (Tiền tố V)
        for _, file_path, file_name, version, description in versioned_scripts:
            current_checksum = self._calculate_checksum(file_path)

            if file_name in applied_migrations:
                # Rule của V: Đã chạy thì KHÔNG ĐƯỢC PHÉP sửa
                if applied_migrations[file_name] != current_checksum:
                    raise Exception(f"🚨 CHECK_SUM_ERROR: File Versioned '{file_name}' đã bị thay đổi sau khi chạy. Hãy tạo version mới (V...) thay vì sửa file cũ!")
                continue

            self._execute_and_log(file_path, file_name, current_checksum, version, description, "INSERT")

        # 4. THỰC THI REPEATABLE MIGRATIONS (Tiền tố R)
        for file_path, file_name, description in repeatable_scripts:
            current_checksum = self._calculate_checksum(file_path)

            if file_name in applied_migrations:
                if applied_migrations[file_name] == current_checksum:
                    continue # Không có gì đổi -> Bỏ qua
                else:
                    # Rule của R: Đã chạy nhưng bị sửa -> Chạy lại và Cập nhật log
                    print(f"  -> 🔄 Repeatable script changed. Re-applying: {file_name}...")
                    self._execute_and_log(file_path, file_name, current_checksum, None, description, "UPDATE")
            else:
                self._execute_and_log(file_path, file_name, current_checksum, None, description, "INSERT")


    def clean(self):
        """Xóa toàn bộ Object trong Database để Rollback Test"""
        print("  -> 🧹 Cleaning database objects...")
        clean_sql = """
        -- 1. Xóa tất cả Foreign Keys trước để tránh lỗi ràng buộc
        DECLARE @Sql NVARCHAR(MAX) = '';
        SELECT @Sql += 'ALTER TABLE ' + QUOTENAME(OBJECT_SCHEMA_NAME(parent_object_id)) + '.' + QUOTENAME(OBJECT_NAME(parent_object_id)) + ' DROP CONSTRAINT ' + QUOTENAME(name) + ';'
        FROM sys.foreign_keys;
        EXEC sp_executesql @Sql;

        -- 2. Xóa tất cả Tables
        SET @Sql = '';
        SELECT @Sql += 'DROP TABLE ' + QUOTENAME(TABLE_SCHEMA) + '.' + QUOTENAME(TABLE_NAME) + ';'
        FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE = 'BASE TABLE';
        EXEC sp_executesql @Sql;

        -- 3. Xóa tất cả Views
        SET @Sql = '';
        SELECT @Sql += 'DROP VIEW ' + QUOTENAME(TABLE_SCHEMA) + '.' + QUOTENAME(TABLE_NAME) + ';'
        FROM INFORMATION_SCHEMA.VIEWS;
        EXEC sp_executesql @Sql;

        -- 4. Xóa tất cả Stored Procedures
        SET @Sql = '';
        SELECT @Sql += 'DROP PROCEDURE ' + QUOTENAME(ROUTINE_SCHEMA) + '.' + QUOTENAME(ROUTINE_NAME) + ';'
        FROM INFORMATION_SCHEMA.ROUTINES WHERE ROUTINE_TYPE = 'PROCEDURE';
        EXEC sp_executesql @Sql;
        
        -- 5. Xóa tất cả Functions
        SET @Sql = '';
        SELECT @Sql += 'DROP FUNCTION ' + QUOTENAME(ROUTINE_SCHEMA) + '.' + QUOTENAME(ROUTINE_NAME) + ';'
        FROM INFORMATION_SCHEMA.ROUTINES WHERE ROUTINE_TYPE = 'FUNCTION';
        EXEC sp_executesql @Sql;

        -- 6. Xóa tất cả Schemas (Trừ dbo và các schema hệ thống)
        SET @Sql = '';
        SELECT @Sql += 'DROP SCHEMA ' + QUOTENAME(name) + ';'
        FROM sys.schemas
        WHERE name NOT IN ('dbo', 'guest', 'sys', 'INFORMATION_SCHEMA')
          AND name NOT LIKE 'db_%'; -- Loại trừ các schema dành cho Database Roles
        EXEC sp_executesql @Sql;
        """
        try:
            self.cursor.execute(clean_sql)
            print("  -> 🧹 Clean hoàn tất.")
        except pyodbc.Error as e:
            self.conn.rollback()
            raise Exception(f"❌ Lỗi khi Clean DB:\n{e}")


    def close(self):
        self.cursor.close()
        self.conn.close()
        