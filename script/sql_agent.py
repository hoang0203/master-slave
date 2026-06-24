import os
import time

import pyodbc
import schedule


from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

class BaseAgent:
    def __init__(self):
        # Đọc cấu hình từ .env
        self.mssql_password = os.getenv("MSSQL_PASSWORD")
        self.db_name = os.getenv("DB_NAME", "master_slave_demo")
        self.db_host = os.getenv("DB_HOST", "localhost")
        self.ha_internal_write_port = os.getenv("HA_INTERNAL_WRITE_PORT", "1433")   # Cổng Ghi (Primary)
        self.ha_internal_read_port = os.getenv("HA_INTERNAL_READ_PORT", "1434")  # Cổng Đọc (Secondary)
        self.base_path = os.path.join(os.getenv("DOCKER_SHARE_PATH"), "backup")

        # Khởi tạo chuỗi kết nối
        self.primary_conn_str = (f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                                 f"SERVER={self.db_host},{self.ha_internal_write_port};"
                                 f"DATABASE={self.db_name};"
                                 f"UID=sa;PWD={self.mssql_password};"
                                 "TrustServerCertificate=yes;")
        
        self.secondary_conn_str = (f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                                 f"SERVER={self.db_host},{self.ha_internal_read_port};"
                                 f"DATABASE={self.db_name};"
                                 f"UID=sa;PWD={self.mssql_password};"
                                 "TrustServerCertificate=yes;")

    def get_connection(self, use_primary=True):
        """Hàm dùng chung để lấy connection, tự động chọn cổng Primary hoặc Secondary"""
        conn_str = self.primary_conn_str if use_primary else self.secondary_conn_str
        print(conn_str)
        return pyodbc.connect(conn_str, autocommit=True, timeout=0)

    def log_message(self, message, is_error=False):
        """Hàm log chuẩn hóa cho toàn bộ các Agent"""
        prefix = "❌" if is_error else "✨"
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {prefix} {message}")


class BackupAgent(BaseAgent):
    def __init__(self):
        super().__init__() # Gọi hàm khởi tạo của Class Cha để lấy Connection

    def _execute_backup_sp(self, fg_name, backup_type):
        # FULL, DIFF chạy vào Primary, LOG chạy vào Secondary
        use_primary = backup_type in ['FULL', 'DIFF']
        port_used = self.ha_internal_write_port if use_primary else self.ha_internal_read_port
        
        self.log_message(f"🚀 Bắt đầu {backup_type} cho {fg_name or 'DB'} qua PORT {port_used}...")
        
        try:
            with self.get_connection(use_primary=use_primary) as conn:
                cursor = conn.cursor()
                sql = """EXEC dbo.sp_backup_database 
                            @FileGroupName=?, 
                            @BackupType=?, 
                            @BasePath=?, @IsLog='0'
                        """
                cursor.execute(sql, (fg_name, backup_type, self.base_path))

                backup_record = None
                while True:
                    if cursor.description is not None:
                        backup_record = cursor.fetchone()
                    while cursor.messages:
                        print(f"  -> SQL: {cursor.messages.pop()[1]}")
                    if not cursor.nextset():
                        break

                self.log_message(f"✅ Backup {backup_type} hoàn tất!")
                if backup_record:
                    self._insert_backup_log(backup_record)
        except Exception as e:
            self.log_message(f"LỖI khi backup: {e}", is_error=True)

    def _insert_backup_log(self, record):
        created_time, file_group, backup_name, file_path, b_type = record
        try:
            with self.get_connection(use_primary=True) as conn:
                cursor = conn.cursor()
                sql = "INSERT INTO dbo.backup_table (created_time, file_group, backup_name, file_path, backup_type) VALUES (?, ?, ?, ?, ?)"
                cursor.execute(sql, (int(created_time), file_group, backup_name, file_path, b_type))
                print("  📝 Đã ghi lịch sử vào dbo.backup_table.")
        except Exception as e:
            self.log_message(f"LỖI ghi log bảng: {e}", is_error=True)
            print((int(created_time), file_group, backup_name, file_path, b_type))

    def run_full_backup(self):
        current_year = datetime.now().year
        self._execute_backup_sp("PRIMARY", "FULL")
        self._execute_backup_sp(f"FG_{current_year}", "FULL")

    def run_diff_backup(self):
        current_year = datetime.now().year
        self._execute_backup_sp("PRIMARY", "DIFF")
        self._execute_backup_sp(f"FG_{current_year}", "DIFF")

    def run_log_backup(self):
        self._execute_backup_sp(None, "LOG")

    def check_and_set_readonly_job(self):
        """Kiểm tra ngày 1/7 hằng năm để khóa Filegroup năm ngoái"""
        now = datetime.now()
        if now.month == 7 and now.day == 1:
            prev_year = now.year - 1
            target_fg = f"FG_{prev_year}"
            self.log_message(f"🔐 ĐÓNG GÓI NĂM CŨ ({prev_year}) THÀNH READ-ONLY...")
            
            # Full backup trước khi khóa
            self._execute_backup_sp(target_fg, "FULL")
            
            try:
                with self.get_connection(use_primary=True) as conn:
                    cursor = conn.cursor()
                    cursor.execute(f"ALTER DATABASE [{self.db_name}] MODIFY FILEGROUP {target_fg} READ_ONLY;")
                    self.log_message(f"Khóa thành công {target_fg}!")
            except Exception as e:
                self.log_message(f"LỖI khi set READ-ONLY cho {target_fg}: {e}", is_error=True)


class PartitionAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        # Đọc đường dẫn lưu Data File từ .env, mặc định fallback về thư mục Linux container
        self.db_data_path = os.path.join(os.getenv("DOCKER_DATA_PATH"),"backup")

    def check_and_create_next_year_partition_job(self):
        """Kiểm tra ngày 1/12 hằng tháng để tạo Partition cho năm sau"""
        now = datetime.now()
        if now.month == 12 and now.day == 1:
            next_year_str = str(now.year + 1) # Chuỗi năm (Ví dụ: "2027")
            
            # Khai báo dung lượng hoàn toàn bằng dạng STRING
            initial_size_mb_str = "10"
            growth_size_mb_str = "10"
            
            self.log_message(f"🏗️ CHUẨN BỊ PARTITION CHO NĂM MỚI ({next_year_str})...")
            
            try:
                with self.get_connection(use_primary=True) as conn:
                    cursor = conn.cursor()
                    
                    # Truyền tất cả tham số dưới dạng String vào Stored Procedure
                    sql = """
                    EXEC dbo.create_new_partition 
                        @BasePath = ?, 
                        @Year = ?, 
                        @SizeMB = ?, 
                        @GrowthMB = ?
                    """
                    cursor.execute(sql, (self.db_data_path, next_year_str, initial_size_mb_str, growth_size_mb_str))
                    
                    while cursor.messages:
                        print(f"  -> SP Output: {cursor.messages.pop()[1]}")
                        
                self.log_message(f"Hoàn tất tạo cấu trúc Partition cho năm {next_year_str} tại {self.db_data_path}!")
            except Exception as e:
                self.log_message(f"LỖI khi chạy SP tạo Partition: {e}", is_error=True)
            

if __name__ == "__main__":
    # Khởi tạo các Agent độc lập
    backup_worker = BackupAgent()
    partition_worker = PartitionAgent()
    
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 🕒 KHỞI ĐỘNG TIẾN TRÌNH AGENT HOÀN CHỈNH...")
    
    # Lên lịch cho BackupAgent
    schedule.every().sunday.at("23:00").do(backup_worker.run_full_backup)
    
    days = [schedule.every().monday, schedule.every().tuesday, schedule.every().wednesday, 
            schedule.every().thursday, schedule.every().friday, schedule.every().saturday]
    for day in days:
        day.at("23:00").do(backup_worker.run_diff_backup)
        
    schedule.every(15).minutes.do(backup_worker.run_log_backup)
    schedule.every().day.at("01:00").do(backup_worker.check_and_set_readonly_job)

    # Lên lịch cho PartitionAgent
    schedule.every().day.at("03:00").do(partition_worker.check_and_create_next_year_partition_job)

    # Vòng lặp vô hạn chạy ngầm
    while True:
        schedule.run_pending()
        time.sleep(1)
        