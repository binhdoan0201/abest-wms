# Bản đặc tả triển khai: Abest WMS

Tài liệu nội bộ của nhóm, đi kèm báo cáo *Phân tích hệ thống thông tin*. Cập nhật: 14/11/2026.

> **Đã thay thế một phần (29/11/2026):** công nghệ và cấu trúc thư mục ở mục 2, 3 (Flask, `db/`, `app/`) là bản nháp ban đầu, **không còn dùng**. Bản chuẩn là `docs/spec/dac-ta-du-an.md` và `docs/spec/chuan-api-cong-nghe.md`: server FastAPI, client chạy riêng, thư mục `server/`, `client/`, `database/`. Tên đề tài theo báo cáo: *Xây dựng hệ thống quản lý vật tư – thiết bị cho doanh nghiệp ABest*.

> **Giả định cần xác nhận:** (1) ngôn ngữ Python với Flask (mục 2); (2) hạn nộp 25/12/2026 (mục 6); (3) nhóm 4 người: A là leader. Đổi giả định nào thì sửa mục tương ứng.

---

## 1. Tên đề tài

| Mục | Nội dung |
|---|---|
| Tên đầy đủ | **Xây dựng hệ thống quản lý vật tư – thiết bị cho doanh nghiệp ABest** (tên cũ: Xây dựng ứng dụng quản lý nhập, cất, soạn, xuất và kiểm kê hàng hóa trong kho cho doanh nghiệp Abest) |
| Tên viết tắt | Abest WMS |
| Tên repo | `abest-wms` |
| Công thức (mẫu Word) | Loại hình: xây dựng hệ thống. Chức năng: quản lý vật tư – thiết bị (nhập, cất, soạn, xuất, kiểm kê). Đối tượng: doanh nghiệp ABest |
| Học phần, GVHD | Phân tích hệ thống thông tin, TS. Đặng Hùng Vĩ, khóa 2023 |

## 2. Ngôn ngữ, công nghệ và CSDL

Mô hình: **client-server, MVC chạy ở server**. Client là trình duyệt (giao diện mobile-first); Python lo toàn bộ logic.

| Hạng mục | Lựa chọn | Ghi chú |
|---|---|---|
| Ngôn ngữ | Python 3.12 | ghim bằng `.python-version` |
| Web framework | Flask 3 (Blueprint) | thay bằng Django nếu cả nhóm quen hơn; khi đó mục 3 đổi cấu trúc |
| ORM | SQLAlchemy 2.0 + psycopg 3 | model ánh xạ lại từ schema, không autogenerate schema |
| Giao diện | Jinja2 + Bootstrap 5 (+ HTMX nếu cần) | |
| Đăng nhập, form | Flask-Login, Flask-WTF (CSRF) | demo dùng tài khoản LOCAL, bỏ SSO |
| CSDL | **PostgreSQL 16** (schema yêu cầu từ 15) | chạy bằng Docker Compose |
| Schema | `db/schema.sql` (v4.1) là bản chuẩn; thay đổi bằng file migration SQL | giữ nguyên trigger, enum, hàm của schema |
| Chất lượng | Ruff (lint, format), pytest, pre-commit | |
| Báo cáo | LaTeX, XeLaTeX, script Python sinh bảng | xem `docs/report/README.md` |

**Ánh xạ MVC.** Model = entity SQLAlchemy + lớp `services.py` (nghiệp vụ). View = template Jinja. Controller = route trong `controllers.py` (nhận request, gọi service, trả view). Luật nghiệp vụ đã có trong trigger (tách quyền, đồng bộ PO, đóng phiếu kiểm kê) thì giữ ở DB, không viết lại bằng Python.

**Việc đầu tiên:** chạy thử `db/schema.sql` trên PostgreSQL sạch và ghi lỗi (nếu có) vào issue. Chưa có ai kiểm tra file này chạy được hay chưa.

## 3. Cấu trúc thư mục

Chia theo module, mỗi module có đủ M-V-C bên trong, để mỗi người làm trong thư mục riêng.

```
abest-wms/
├── README.md
├── requirements.txt            # ghim phiên bản
├── pyproject.toml              # cấu hình ruff, pytest
├── docker-compose.yml          # db + app
├── .env.example                # không commit .env thật
├── .gitignore  .gitattributes  .editorconfig  .pre-commit-config.yaml
├── .github/
│   ├── CODEOWNERS
│   ├── pull_request_template.md
│   └── workflows/ci.yml
├── db/
│   ├── schema.sql              # v4.1, chỉ người phụ trách schema sửa
│   ├── migrations/             # 20261125_1030_inbound_add_xxx.sql
│   └── seed/                   # dữ liệu mẫu cho demo
├── app/
│   ├── __init__.py             # create_app(): tự quét app/modules/*
│   ├── config.py
│   ├── extensions.py
│   ├── shared/                 # chỉ leader sửa
│   │   ├── base_model.py  enums.py  security.py  errors.py  utils.py
│   │   └── templates/layout.html
│   └── modules/
│       ├── auth/               # mỗi module cùng cấu trúc:
│       │   ├── models.py       #   M: entity
│       │   ├── services.py     #   M: nghiệp vụ
│       │   ├── forms.py
│       │   ├── controllers.py  #   C: blueprint, route
│       │   └── templates/auth/ #   V
│       ├── catalog/  inbound/  putaway/  inventory/  outbound/
│       └── (tùy chọn) cyclecount/  taskboard/  approval/
├── tests/                      # phản chiếu app/modules
├── docs/
│   ├── SPEC.md                 # file này
│   └── report/                 # dự án LaTeX (main.tex, muc/, data/, scripts/)
└── tools/                      # script phụ (nạp seed, kiểm tra schema)
```

## 4. Quy tắc đặt tên và chống lỗi khi gộp nhánh

### 4.1 Tên

| Đối tượng | Quy tắc | Ví dụ |
|---|---|---|
| Biến, tham số | `snake_case`, tên đầy đủ nghĩa | `received_qty`, `grn_id` |
| Hàm, phương thức | `snake_case`, bắt đầu bằng động từ: `get_`, `list_`, `create_`, `update_`, `validate_`, `confirm_`, `calculate_` | `create_grn()`, `list_open_tasks()` |
| Class | `PascalCase`, model số ít | `Grn`, `GrnLine`, `GrnService` |
| Hằng số, giá trị enum | `UPPER_SNAKE`, đúng giá trị enum trong DB | `PENDING_D1` |
| Enum Python | `PascalCase` + `Type`, khớp tên kiểu DB | `GrnStatusType` |
| Nội bộ | tiền tố `_` | `_build_query()` |
| File, thư mục Python | `snake_case` | `inbound/services.py` |
| Bảng, cột DB | giữ đúng schema: `snake_case`, bảng số nhiều | `grn_lines` |
| Blueprint | tên module | `inbound` |
| Endpoint | `<module>.<hành_động>` | `inbound.grn_detail` |
| URL | tiền tố module, `kebab-case` | `/inbound/grns/<id>/lines` |
| Template | `templates/<module>/<tên>.html` | `inbound/grn_detail.html` |
| Test | `test_<hàm>_<tình_huống>_<kết_quả>` | `test_create_grn_missing_po_raises_error` |
| Mã trong báo cáo | `MOD-xx-yy`, `ENT-xx`, `FR-xx`, `DF-xx` | ghi mã này vào docstring của hàm tương ứng |

Không dùng `import *`. Comment, docstring bằng tiếng Anh; chuỗi hiển thị cho người dùng bằng tiếng Việt. Hàm công khai có type hint.

### 4.2 Chống lỗi khi gộp nhánh

1. Một công cụ định dạng chung: **Ruff format**, dòng tối đa 100 ký tự, chạy bằng pre-commit và CI. Không qua định dạng thì không merge.
2. `.gitattributes` có `* text=auto eol=lf` để Windows và Mac không chênh CRLF/LF.
3. `app/shared/` và `db/schema.sql` chỉ leader (hoặc người phụ trách schema) sửa. Ai cần thêm thì mở PR riêng, nhỏ.
4. `create_app()` tự quét `app/modules/*/controllers.py` và `models.py`; thêm module không phải sửa file chung.
5. Template, static, URL, class CSS đều nằm dưới thư mục hoặc tiền tố của module (`inbound-...`).
6. Migration SQL đặt tên theo timestamp: `YYYYMMDD_HHMM_<module>_<mô_tả>.sql`, tránh hai người cùng tạo số 007.
7. Gọi chéo module chỉ qua `services.py` của module kia, không đọc thẳng model của họ.
8. Báo cáo LaTeX: mỗi mục một file `.tex`, mỗi file một chủ; không sửa `generated/` bằng tay.

## 5. Quy trình Git

### 5.1 Nhánh

```
main        bản ổn định, mỗi mốc gắn tag (v0.1, v0.2, ..., v1.0)
develop     nhánh tích hợp
feature/<module>-<mô-tả>    feature/inbound-grn-receiving
fix/<module>-<mô-tả>        fix/putaway-null-location
docs/<mục>-<mô-tả>          docs/muc4-ipo-nhap-kho
chore/<mô-tả>               chore/docker-compose
```

### 5.2 Quy trình hằng ngày

```bash
git switch develop && git pull
git switch -c feature/inbound-grn-receiving
# ... code, test ...
ruff format . && ruff check . && pytest
git add <đúng các file> && git commit -m "feat(inbound): add GRN line validation"
git fetch origin && git rebase origin/develop      # chỉ rebase nhánh của riêng mình
git push -u origin feature/inbound-grn-receiving   # rồi mở Pull Request vào develop
```

- Commit: `type(scope): mô tả`. `type` thuộc `feat fix docs refactor test chore`; `scope` là tên module (`inbound`, `putaway`, `report`...).
- PR vào `develop`: tối thiểu 1 người duyệt (leader duyệt chính, thành viên duyệt chéo), CI xanh, squash merge, dưới khoảng 400 dòng, một mục đích.
- Cuối mỗi tuần leader gộp `develop` vào `main` và gắn tag.
- `develop` hỏng build thì người gây lỗi sửa trước mọi việc khác.
- Không viết lại lịch sử trên nhánh dùng chung.

### 5.3 Chống push nhầm nhánh

1. **GitHub Ruleset cho `main` và `develop` (lớp chặn thật):** bắt buộc PR, bắt buộc CI, cấm force push và xóa nhánh, **không cho admin bỏ qua** (để leader cũng không push thẳng được).
2. **Ép tên nhánh:** Ruleset chỉ cho phép `feature/*`, `fix/*`, `docs/*`, `chore/*`.
3. **Hook `pre-push` ở máy** (lớp phụ, có thể bị `--no-verify`):

```bash
#!/usr/bin/env bash
# .githooks/pre-push   (bật: git config core.hooksPath .githooks)
branch=$(git rev-parse --abbrev-ref HEAD)
if [[ "$branch" == "main" || "$branch" == "develop" ]]; then
  echo "Không push thẳng lên $branch. Tạo nhánh feature/* và mở PR."; exit 1
fi
```

4. **Hook `commit-msg`:** từ chối commit không khớp `^(feat|fix|docs|refactor|test|chore)\([a-z0-9-]+\): .{3,}`.
5. **CODEOWNERS:** mỗi thư mục module và mỗi file `.tex` gắn với chủ sở hữu, sửa ngoài phạm vi sẽ tự yêu cầu họ duyệt.
6. **Cấu hình máy:** `git config push.default simple` và `git config push.autoSetupRemote true`; hiển thị tên nhánh trên terminal hoặc thanh trạng thái VS Code.
7. **Lỡ commit nhầm vào `develop` ở máy (chưa push):** `git branch feature/xxx` rồi `git reset --hard origin/develop`.

Mẫu `.github/CODEOWNERS`:

```
/app/shared/                  @leader-A
/db/                          @leader-A @member-C
/app/modules/auth/            @leader-A
/app/modules/catalog/         @leader-A
/app/modules/inbound/         @member-B
/app/modules/putaway/         @member-C
/app/modules/inventory/       @member-C
/app/modules/outbound/        @member-D
/docs/report/muc/01-*         @leader-A
/docs/report/muc/02-*         @member-B
/docs/report/muc/03-*         @member-C
/docs/report/muc/04-*         @member-D
```

## 6. Phân công

Thành viên: **A** (leader), **B**, **C**, **D**. Hạn giả định: nộp 25/12/2026.

### 6.1 Lát cắt demo và nhánh đảm nhận

Kịch bản demo: *nhập hàng, cất, tạo đơn xuất, soạn theo FEFO, xuất kho, tồn giảm*. Cột "module báo cáo" là các `MOD-xx-yy` (chỉ làm phần cốt lõi, bỏ SSO, ERP thật, offline).

| Mã | Module code | Nội dung demo | Module báo cáo | Người | Nhánh gốc | Hạn |
|---|---|---|---|---|---|---|
| M1 | `auth`, `catalog`, `taskcore` | Đăng nhập, 4 vai trò, danh mục SKU, vị trí, NCC, khách; tạo và giao task | 10-01, 10-02, 10-03, 06-01 | A | `feature/auth-*`, `feature/catalog-*`, `feature/taskcore-*` | 29/11 |
| M2 | `inbound` | Seed PO, tạo GRN, đếm mù, chênh lệch, duyệt một cấp, in tem (giả lập) | 01-01, 01-03 đến 01-06, 07-01, 07-02 | B | `feature/inbound-*` | 06/12 |
| M3 | `putaway`, `inventory` | Sinh task cất, gợi ý vị trí, xác nhận cất, tồn theo SKU, vị trí, lô, sổ giao dịch | 02-01 đến 02-03, 05-01, 05-02, 05-04 | C | `feature/putaway-*`, `feature/inventory-*` | 06/12 |
| M4 | `outbound` | Seed đơn xuất, cấp phát FEFO, pick, đóng gói, GI, trừ tồn | 03-01 đến 03-05, 03-08 đến 03-10, 03-12, 03-13 | D | `feature/outbound-*` | 13/12 |
| M5 (tùy chọn) | `cyclecount` | Lập phiếu, đếm mù, đếm lại, chuyển duyệt | 05-09 đến 05-14 | C | `feature/cyclecount-*` | 20/12 |
| M6 (tùy chọn) | `taskboard`, `approval` | Bảng tiến độ ca, duyệt D2 | 06-07, 07-10 đến 07-14 | A, B | `feature/taskboard-*`, `feature/approval-*` | 20/12 |

### 6.2 Phân công báo cáo (nhánh `docs/*`)

Báo cáo mục 1 đến 5 đã có bản nháp đầy đủ (do script sinh từ `docs/report/data/`). Mỗi người **rà soát, sửa nội dung và số liệu** phần của mình.

| Mục | Phụ trách | Việc | Hạn | Nhánh |
|---|---|---|---|---|
| Bìa, mục 1 | A | Điền tên, MSSV, lớp; rà bảng so sánh phần mềm; chốt các điểm lệch ở Bảng 1.3 | 18/11 | `docs/muc1-ten-de-tai` |
| Mục 2 | B | Rà FR, NFR, quy tắc; chốt số liệu đề xuất với Abest | 22/11 | `docs/muc2-yeu-cau` |
| Mục 3 | C | Rà 30 đối tượng, 11 phân hệ, hình 3.1 | 25/11 | `docs/muc3-doi-tuong` |
| Mục 4.1, 4.2 | Mỗi người rà IPO phân hệ của mình: A: MOD-06, 10, 11. B: MOD-01, 07. C: MOD-02, 05, 08. D: MOD-03, 04, 09 | 06/12 | `docs/muc4-ipo-<phân-hệ>` |
| Mục 5 | D | Rà CRUD (sinh từ IPO) và 45 luồng dữ liệu; bổ sung luồng thiếu | 09/12 | `docs/muc5-crud-dataflow` |
| Mục 6 | C | Thiết kế CSDL, ERD 3 đến 4 sơ đồ, từ điển dữ liệu 57 bảng | 13/12 | `docs/muc6-csdl` |
| Mục 7 | A | Bảng phân công, tiến độ hằng tuần | 22/12 | `docs/muc7-quan-ly` |
| Rà soát | A, cả nhóm | Đọc chéo, xóa dấu vết mẫu, xuất PDF | 22/12 | `docs/final-review` |

### 6.3 Mốc chung

| Hạn | Mốc |
|---|---|
| 15/11 | Repo, ruleset, Docker, `schema.sql` chạy được, khung báo cáo build được |
| 29/11 | M1 xong: đăng nhập và danh mục chạy |
| 06/12 | M2, M3 xong; báo cáo mục 1 đến 4 đã rà |
| 13/12 | M4 xong; mục 5 và 6 xong |
| 18/12 | Ghép luồng end-to-end, dữ liệu seed, kịch bản demo |
| 22/12 | Đóng băng tính năng; báo cáo hoàn chỉnh |
| 25/12 | Gắn tag `v1.0`, nộp báo cáo PDF, demo |

Mục 7.3 của báo cáo (theo dõi hàng tuần) cập nhật mỗi thứ Hai: ngày, người, task, phần trăm, hạn.
