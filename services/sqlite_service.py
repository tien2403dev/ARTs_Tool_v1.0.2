import sqlite3
import sys
import os
from pathlib import Path



def get_app_dir():
    """
    Trả về thư mục gốc của ứng dụng.

    - Khi chạy bằng Python:
        ARTs_App/

    - Khi chạy bằng EXE:
        Thư mục chứa file exe
    """

    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent

    return Path(__file__).resolve().parent.parent


APP_DIR = get_app_dir()

# DB_DIR = APP_DIR / "database" db lưu trực tiếp trên project làm ảnh hưởng khi có nhiều người dùng
##update db lưu trên máy của từng người để không làm ảnh hương khi có nhiều nguowif dùng cùng lúc
DB_DIR = (
    Path(os.getenv("LOCALAPPDATA"))
    / "ARTs_App"
    / "database"
)

DB_PATH = DB_DIR / "app.db"


class SQLiteService:

    def __init__(self):

        DB_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        self.conn = sqlite3.connect(
            DB_PATH,
            check_same_thread=False
        )

        self.create_table()

    def create_table(self):

        cursor = self.conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

           
           
            File_Date TEXT,
           
            EQPID TEXT,
            LOTID TEXT,
            ZONE TEXT,
            SLOT TEXT,
            FULLSITE TEXT,
            BIN TEXT,
            SCRAP TEXT,
            QTY TEXT,
            BCODE TEXT,

            Fail INTEGER,
            Handler TEXT,
            EQP TEXT,
            Model TEXT
        )
        """)

        self.conn.commit()

    def clear_table(self):
        cursor = self.conn.cursor()

        cursor.execute(
            "DROP TABLE IF EXISTS data"
        )

        self.conn.commit()

        self.create_table()

        self.create_indexes()

    def insert_dataframe(self, df):

        df.to_sql(
            "data",
            self.conn,
            if_exists="append",
            index=False,
            chunksize=50000
        )

        self.create_indexes()

    def create_indexes(self):

        cursor = self.conn.cursor()

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_eqp ON data(EQP)"
        )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_model ON data(Model)"
        )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_handler ON data(Handler)"
        )

        self.conn.commit()

    def get_all_data(self):

        cursor = self.conn.cursor()

        cursor.execute(
            "SELECT * FROM data"
        )

        return cursor.fetchall()

    def get_headers(self):

        cursor = self.conn.cursor()

        cursor.execute(
            "PRAGMA table_info(data)"
        )

        return [
            row[1]
            for row in cursor.fetchall()
        ]

    def close(self):

        if self.conn:
            self.conn.close()
    ##### LOẠI BỎ DỮ LIỆU TRÙNG LẶP CHO BỘ LỌC
    def get_distinct_values(
            self,
            column_name
    ):

        cursor = self.conn.cursor()

        if column_name == "SLOT":

            query = f"""
            SELECT DISTINCT {column_name}
            FROM data
            WHERE {column_name} IS NOT NULL
              AND {column_name} != ''
            ORDER BY CAST({column_name} AS INTEGER)
            """

        else:

            query = f"""
            SELECT DISTINCT {column_name}
            FROM data
            WHERE {column_name} IS NOT NULL
              AND {column_name} != ''
            ORDER BY {column_name}
            """

        cursor.execute(query)

        return [
            str(row[0])
            for row in cursor.fetchall()
        ]

    ####LẤY SCRAP CODE CHO BỘ LỌC
    def get_scrap_codes(self):

        cursor = self.conn.cursor()

        cursor.execute("""
                       SELECT SCRAP
                       FROM data
                       WHERE SCRAP IS NOT NULL
                         AND SCRAP != ''
              AND SCRAP != '-'
                       """)

        scrap_codes = set()

        for row in cursor.fetchall():

            scrap_text = str(row[0]).strip()

            if (
                    not scrap_text
                    or scrap_text == "-"
            ):
                continue

            for item in scrap_text.split(","):

                item = item.strip()

                if not item:
                    continue

                code = item.split(":")[0].strip()

                if code == "0":
                    code = "0000"

                if (
                        code.isdigit()
                        and len(code) == 4
                ):
                    scrap_codes.add(code)

        return sorted(
            scrap_codes,
            key=int
        )

    ####THOONGS KE DU LIEUU CHO HANDLER

    # def get_handler_summary(
    #         self,
    #         eqp
    # ):
    def get_handler_monthly_summary(
            self,
            eqp,
            handler
    ):

        cursor = self.conn.cursor()

        zones = [
            "A",
            "B",
            "C",
            "D",
            "E",
            "F"
        ]

        result = []

        for zone in zones:
            cursor.execute(
                """
                SELECT COALESCE(
                               SUM(
                                       CAST(QTY AS INTEGER)
                               ),
                               0
                       ),
                       COALESCE(
                               SUM(
                                       CAST(Fail AS INTEGER)
                               ),
                               0
                       )
                FROM data
                WHERE EQP = ?
                  AND Handler = ?
                  AND ZONE = ?
                """,
                (
                    eqp,
                    str(handler),
                    zone
                )
            )

            qty, fail = cursor.fetchone()

            qty = int(qty or 0)

            fail = int(fail or 0)

            passed = qty - fail

            yield_rate = (
                round(
                    passed * 100 / qty,
                    2
                )
                if qty > 0
                else 0
            )

            result.append(
                (
                    zone,
                    qty,
                    passed,
                    fail,
                    f"{yield_rate:.2f}%"
                )
            )

        return result

    ###daily summary

    def get_handler_daily_summary(
            self,
            eqp,
            handler,
            file_date
    ):

        cursor = self.conn.cursor()

        zones = ["A", "B", "C", "D", "E", "F"]

        result = []

        for zone in zones:

            cursor.execute(
                """
                SELECT COALESCE(
                               SUM(
                                       CAST(QTY AS INTEGER)
                               ),
                               0
                       ),
                       COALESCE(
                               SUM(
                                       CAST(Fail AS INTEGER)
                               ),
                               0
                       )
                FROM data
                WHERE EQP = ?
                  AND Handler = ?
                  AND File_Date = ?
                  AND ZONE = ?
                """,
                (
                    eqp,
                    str(handler),
                    file_date,
                    zone
                )
            )

            row = cursor.fetchone()

            if row is None:

                qty = 0
                fail = 0

            else:

                qty, fail = row

            qty = int(qty or 0)

            fail = int(fail or 0)

            passed = qty - fail

            yield_rate = (
                round(
                    passed * 100 / qty,
                    2
                )
                if qty > 0
                else 0
            )

            result.append(
                (
                    zone,
                    qty,
                    passed,
                    fail,
                    f"{yield_rate:.2f}%"
                )
            )

        return result

    ####LAY DU LIEU CHO TAB SUMMARY
    def get_summary_data(
            self,
            eqp
    ):

        cursor = self.conn.cursor()

        error_codes = self.get_scrap_codes()

        result = []

        cursor.execute(
            """
            SELECT File_Date,
                   COALESCE(
                           SUM(
                                   CAST(QTY AS INTEGER)
                           ),
                           0
                   ),
                   COALESCE(
                           SUM(
                                   CAST(Fail AS INTEGER)
                           ),
                           0
                   )
            FROM data
            WHERE EQP = ?
            GROUP BY File_Date
            ORDER BY File_Date
            """,
            (eqp,)
        )

        daily_rows = cursor.fetchall()

        for file_date, qty, fail in daily_rows:

            qty = int(qty or 0)

            fail = int(fail or 0)

            out = qty - fail

            yield_rate = (
                round(
                    out * 100 / qty,
                    2
                )
                if qty > 0
                else 0
            )

            code_count = {
                code: 0
                for code in error_codes
            }

            cursor.execute(
                """
                SELECT SCRAP
                FROM data
                WHERE EQP = ?
                  AND File_Date = ?
                """,
                (
                    eqp,
                    file_date
                )
            )

            for (scrap_text,) in cursor.fetchall():

                if not scrap_text:
                    continue

                scrap_text = str(
                    scrap_text
                ).strip()

                if scrap_text == "-":
                    continue

                for item in scrap_text.split(","):

                    item = item.strip()

                    if not item:
                        continue

                    code = item.split(":")[0]

                    if code == "0":
                        code = "0000"

                    if code in code_count:
                        code_count[code] += 1

            row = [
                file_date,
                qty,
                out,
                fail,
                f"{yield_rate:.2f}%"
            ]

            for code in error_codes:
                count = code_count[code]

                row.append(
                    "" if count == 0 else count
                )

            result.append(
                row
            )

        return result
    ####LAY DU LIEU CHO 4 HANDLER
    def get_handler_summary_data(
            self,
            eqp,
            handler
    ):

        cursor = self.conn.cursor()

        error_codes = self.get_scrap_codes()

        result = []

        cursor.execute(
            """
            SELECT File_Date,
                   COALESCE(
                           SUM(CAST(QTY AS INTEGER)),
                           0
                   ),
                   COALESCE(
                           SUM(CAST(Fail AS INTEGER)),
                           0
                   )
            FROM data
            WHERE EQP = ?
              AND Handler = ?
            GROUP BY File_Date
            ORDER BY File_Date
            """,
            (
                eqp,
                str(handler)
            )
        )

        daily_rows = cursor.fetchall()

        for file_date, qty, fail in daily_rows:

            qty = int(qty or 0)

            fail = int(fail or 0)

            out = qty - fail

            yield_rate = (
                round(out * 100 / qty, 2)
                if qty > 0
                else 0
            )

            code_count = {
                code: 0
                for code in error_codes
            }

            cursor.execute(
                """
                SELECT SCRAP
                FROM data
                WHERE EQP = ?
                  AND Handler = ?
                  AND File_Date = ?
                """,
                (
                    eqp,
                    str(handler),
                    file_date
                )
            )

            for (scrap_text,) in cursor.fetchall():

                if not scrap_text:
                    continue

                scrap_text = str(scrap_text).strip()

                if scrap_text == "-":
                    continue

                for item in scrap_text.split(","):

                    item = item.strip()

                    if not item:
                        continue

                    code = item.split(":")[0]

                    if code == "0":
                        code = "0000"

                    if code in code_count:
                        code_count[code] += 1

            row = [
                file_date,
                qty,
                out,
                fail,
                f"{yield_rate:.2f}%"
            ]

            for code in error_codes:
                count = code_count[code]

                row.append(
                    "" if count == 0 else count
                )

            result.append(row)

        return result
    ####DU LIEU PPM
    def get_handler_ppm_summary_data(
            self,
            eqp,
            handler
    ):

        summary_data = self.get_handler_summary_data(
            eqp,
            handler
        )

        result = []

        for row in summary_data:

            qty = int(row[1] or 0)

            ppm_row = row[:5]

            for value in row[5:]:
                error_qty = (
                    int(value)
                    if value != ""
                    else 0
                )

                ppm = (
                    round(
                        error_qty * 1000000 / qty,
                        0
                    )
                    if qty > 0
                    else 0
                )

                ppm_row.append(
                    "" if ppm == 0 else int(ppm)
                )

            result.append(ppm_row)

        return result

    def get_summary_headers(self):

        return [
            "Date",
            "In",
            "Out",
            "Fail",
            "Cum Yield"
        ] + self.get_scrap_codes()
    ####PPM SUMMARY
    def get_ppm_summary_data(
            self,
            eqp
    ):

        summary_data = self.get_summary_data(
            eqp
        )

        result = []

        for row in summary_data:

            file_date = row[0]

            qty = int(
                row[1] or 0
            )

            out = row[2]

            fail = row[3]

            yield_rate = row[4]

            ppm_row = [
                file_date,
                qty,
                out,
                fail,
                yield_rate
            ]

            for value in row[5:]:
                error_qty = (
                    int(value)
                    if value != ""
                    else 0
                )

                ppm = (
                    round(
                        error_qty * 1000000 / qty,
                        0
                    )
                    if qty > 0
                    else 0
                )

                ppm_row.append(
                    "" if ppm == 0 else int(ppm)
                )

            result.append(
                ppm_row
            )

        return result

    def get_ppm_headers(self):

        return [
            "Date",
            "In",
            "Out",
            "Fail",
            "Cum Yield"
        ] + self.get_scrap_codes()