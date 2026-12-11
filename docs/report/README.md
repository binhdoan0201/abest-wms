# Báo cáo Phân tích hệ thống thông tin: Abest WMS

Bố cục theo đúng 7 mục của mẫu Word (Khoa CNTT, ĐH Kiến trúc Đà Nẵng), thêm mục 8 về kiến trúc client -- server và giao thức socket (phần cài đặt, môn Lập trình mạng). Ảnh client desktop ở `figs/`.
Bản PDF mới nhất: `Bao_Cao_LTM.pdf` (chép từ `build/main.pdf` sau khi biên dịch).

## Biên dịch
- Overleaf: Menu > Compiler > **XeLaTeX**, bấm Recompile.
- Máy có Perl (TeX Live, Git Bash): `latexmk -xelatex main.tex`.
- Máy Windows dùng MiKTeX không có Perl (latexmk báo thiếu `perl`): chạy tay trong thư mục này
  ```
  python scripts/gen_tex.py
  xelatex -output-directory=build main.tex
  bibtex build/main
  xelatex -output-directory=build main.tex
  xelatex -output-directory=build main.tex
  ```
  Kết quả ở `build/main.pdf` (thư mục `build/` không đưa lên git).
- Phông: Noto Sans. Nếu máy không cài phông này vào hệ điều hành, `styles/dau.sty` tự nạp theo tên tệp
  `NotoSans-*.ttf` của gói `noto` (MiKTeX, TeX Live đều có); thiếu nữa mới dùng Latin Modern.

## Điền thông tin bìa
Sửa các lệnh `\tvA ... \msD`, `\lopsv` ở đầu `main.tex`. Tên thành viên dùng chung cho bìa và mục 7.
Đã điền đủ họ tên, mã số sinh viên và lớp.

## Cách sinh bảng
Các bảng lớn nằm trong `generated/`, **được sinh tự động**, đừng sửa tay.
Muốn sửa nội dung: sửa file trong `data/` rồi chạy `python scripts/gen_tex.py`.

| File dữ liệu | Nội dung | Dùng ở |
|---|---|---|
| `data/modules.txt` | phân hệ, nhóm chức năng, module (IPO + CRUD). Mỗi dòng 11 trường ngăn bằng `\|`, mục con ngăn bằng `;` | mục 3.2, 4, 5.1 |
| `data/entities.txt` | 30 đối tượng và ánh xạ sang 57 bảng | mục 3.1, 5, 6 |
| `data/fr.txt`, `nfr.txt`, `rules.txt` | yêu cầu chức năng, phi chức năng, quy tắc Q | mục 2 |
| `data/flows.txt` | 45 luồng dữ liệu | mục 5.2 |
| `data/sql_tables.json` | cấu trúc 57 bảng, trích từ `wms_database_schema_v4_1.sql` | mục 3.1, 6 |
| `data/sql_enums.json` | 20 kiểu ENUM của lược đồ (giá trị hợp lệ) | mục 6.2 |
| `data/tables.txt` | tên tiếng Việt và mô tả ngắn của từng bảng | mục 6 |
| `data/col_desc.txt` | mô tả tiếng Việt của từng cột (`cot\|mô tả` hoặc `bang.cot\|mô tả`) | mục 6.2 |

Ký hiệu CRUD trong `modules.txt`: `c14,23 r3,12 u9 d6` nghĩa là tạo ENT-14, ENT-23; đọc ENT-03, ENT-12; cập nhật ENT-09; xóa ENT-06.

Mục 6: cột khóa chính, khóa ngoại không có trong `col_desc.txt` được tự sinh mô tả; cột khác thiếu mô tả
thì script dừng và báo tên cột. Năm nhóm bảng và tọa độ các ô trong sơ đồ ERD khai báo ở `CLUSTERS`,
`LAYOUT`, `EDGE` trong `scripts/gen_tex.py`.
