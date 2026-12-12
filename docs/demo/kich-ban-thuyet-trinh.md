# Tài liệu thuyết trình và luồng trình bày demo ABEST WMS

Tài liệu cho buổi trình bày trước giảng viên (TS. Đặng Hùng Vĩ). Đề tài: **Xây dựng hệ thống quản lý vật tư – thiết bị cho doanh nghiệp ABEST**. Bản dùng để demo: tag `v0.1.4-demo`.

Tài liệu gồm ba phần:

- **Luồng trình bày:** mỗi đoạn chiếu gì, làm gì, nói ý gì.
- **Dàn ý slide:** dùng khi làm slide.
- **Câu hỏi giảng viên có thể hỏi**, kèm ý trả lời.

Cách dựng hai máy, cài đặt và xử lý sự cố nằm ở [huong-dan-demo-hai-may.md](huong-dan-demo-hai-may.md). Số liệu và hình lấy từ báo cáo `docs/report/Bao_Cao_LTM.pdf`, chủ yếu chương 8 (Kiến trúc client – server và giao thức socket). Số hình, số bảng ghi theo bản PDF hiện tại.

---

## 1. Tóm tắt buổi trình bày

Thứ tự trình bày theo đúng yêu cầu của giảng viên: **ứng dụng client – server đứng riêng → phân hệ → chức năng → mô đun → thao tác luồng chính**.

| # | Đoạn | Thời gian | Chiếu gì | Người trình bày (gợi ý) |
|---|---|---|---|---|
| 1 | Mở đầu: đề tài, nhóm | 2 phút | Slide 1–2 | Bình |
| 2 | Yêu cầu của giảng viên và kiến trúc client – server | 3 phút | Slide 3–4 | Bình |
| 3 | Server: IP, socket, nhật ký gói tin | 2 phút | Máy A: console server | Bình |
| 4 | Giao thức gói tin | 3 phút | Slide 5–6 | Bình |
| 5 | Demo Phần 0: phân hệ → chức năng → mô đun | 5 phút | Máy B: trình diễn | Bình |
| 6 | Demo Phần 1–2: tổng quan, nhập kho có lệch | 5 phút | Máy B: trình diễn | Phước (nhập kho), Hiếu (phê duyệt) |
| 7 | Demo Phần 3: xuất kho | 4 phút | Máy B: trình diễn | Cường |
| 8 | Demo Phần 4: kiểm kê | 3 phút | Máy B: trình diễn | Phước (kiểm kê), Hiếu (phê duyệt) |
| 9 | Kết thúc: console server, kiểm thử, kết luận | 2 phút | Máy A: console; slide 7–8 | Bình |
| 10 | Hỏi đáp | còn lại | Máy B: thao tác tay | Cả nhóm |

Tổng khoảng 30 phút. Cột "Người trình bày" chia theo mô đun mỗi người phụ trách trong README; nhóm có thể đổi. Nếu bị giới hạn thời gian, rút đoạn 4 còn một slide và bật **Tự chạy** ở Phần 0.

**Cách chạy khi trình bày:**

- **Máy A:** chỉ chạy server, để yên cho xem console.
- **Máy B:** chạy trình diễn với mọi vai trò, ở chế độ **từng bước**. Mỗi lần bấm **Bước tiếp** (F8), nói trước bước đó làm gì, bấm, rồi chỉ vào kết quả.
- **Một máy chiếu:** chỉ cần chuyển hình sang máy A ở đoạn 3 và đoạn 9.

---

## 2. Chuẩn bị (làm xong trước giờ trình bày)

**Hôm trước**

- [ ] Hai máy đã ở bản `v0.1.4-demo`: chạy `git fetch --tags; git checkout v0.1.4-demo`.
- [ ] Máy A đã mở cổng 9000 và gỡ luật tường lửa chặn `python.exe` (mục 1.1 của hướng dẫn).
- [ ] Diễn tập trọn buổi một lần, có bấm giờ.

**Trước giờ trình bày 15 phút**

- [ ] Hai máy vào cùng hotspot điện thoại (Wi-Fi của trường có thể chặn các máy kết nối thẳng với nhau).
- [ ] Mở Docker Desktop trên máy A, rồi chạy:
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\chuan_bi_demo.ps1
  ```
  Đợi console hiện "Socket lắng nghe : 0.0.0.0:9000".
- [ ] Ghi lại IP máy A từ dòng "Địa chỉ kết nối" của card Wi-Fi (không lấy 172.x hay 192.168.106.x, đó là card ảo).
- [ ] Trên máy B, kiểm tra kết nối: `Test-NetConnection <IP máy A> -Port 9000` phải ra `TcpTestSucceeded : True`.
- [ ] Mở sẵn trên máy B, chưa bấm gì:
  ```powershell
  python -m desktop.trinh_dien --host <IP máy A>
  ```
  Bảng trình diễn tô vàng bước đầu tiên của Phần 0. Không tích "Tự chạy".
- [ ] Mở sẵn báo cáo PDF ở chương 8 và file slide.

**Không** chạy lại `chuan_bi_demo.ps1` sau khi đã bắt đầu trình diễn: lệnh này xóa dữ liệu đang có.

---

## 3. Luồng trình bày chi tiết

Ở mỗi đoạn: **Chiếu** là màn hình đang lên máy chiếu, **Làm** là thao tác, **Nói** là các ý cần nói (không cần đọc thuộc).

### Đoạn 1. Mở đầu (2 phút)

- **Chiếu:** slide 1–2.
- **Nói:**
  - Tên đề tài, giảng viên hướng dẫn, bốn thành viên và phần việc của từng người.
  - Bài toán: kho của doanh nghiệp ABEST nhận hàng từ đơn mua của ERP, cất lên kệ, soạn và xuất theo đơn bán, định kỳ kiểm kê. Chênh lệch số lượng phải qua phê duyệt nhiều cấp.

### Đoạn 2. Yêu cầu và kiến trúc (3 phút)

- **Chiếu:** slide 3 (bảng 8.1 của báo cáo), slide 4 (sơ đồ hình 8.1).
- **Nói:**
  - Đọc lần lượt từng yêu cầu của môn học và cách ứng dụng đáp ứng:
    - ứng dụng client – server đứng riêng;
    - server hiện IP và socket;
    - server nhận gói chuỗi hoặc gói tệp, xử lý rồi trả kết quả;
    - **không dùng HTTP, HTTPS, API hay microservice**.
  - **Server** là chương trình Python dùng `socketserver.ThreadingTCPServer`: mỗi client một luồng riêng, server đọc và ghi CSDL PostgreSQL.
  - **Client** là ứng dụng desktop Tkinter, nói chuyện với server **chỉ qua TCP socket**; client không kết nối trực tiếp CSDL.
  - Trong buổi demo, máy A chạy server và CSDL, máy B chạy client.

### Đoạn 3. Server: IP, socket, nhật ký gói tin (2 phút)

- **Chiếu:** máy A, cửa sổ console server.
- **Nói, chỉ vào từng dòng:**
  - "Socket lắng nghe 0.0.0.0:9000": server mở socket TCP ở cổng 9000, trên mọi card mạng.
  - "Địa chỉ kết nối": các IP của máy. Client trong mạng LAN dùng IP card Wi-Fi.
  - "CSDL": server kết nối CSDL nào. "Số lệnh hỗ trợ 92": server xử lý 92 lệnh.
  - Từ đây, mỗi kết nối và mỗi gói tin đến đều được ghi một dòng: lệnh, kích thước gói gửi và gói nhận, tài khoản, kết quả, thời gian xử lý.

### Đoạn 4. Giao thức gói tin (3 phút)

- **Chiếu:** slide 5 (khuôn gói tin, hình 8.2), slide 6 (ví dụ gói và mã lỗi).
- **Nói:**
  - TCP là luồng byte, không giữ ranh giới gói. Vì vậy mỗi gói tự ghi độ dài: **4 byte độ dài (big-endian) + phần đầu JSON UTF-8 + nội dung tệp nếu có**. Bên nhận đọc đủ 4 byte, rồi đọc đủ N byte, không giả định một lần `recv` là một gói.
  - **Ba loại gói:**
    - gói chuỗi: lệnh và dữ liệu;
    - gói tệp: phần đầu có tên và kích thước tệp, tiếp theo là nội dung tệp;
    - gói kết quả: mã trạng thái, kèm dữ liệu hoặc lỗi.
  - `id` do client đặt, server trả lại nguyên giá trị để client ghép đúng câu trả lời.
  - Giới hạn: phần đầu 8 MB, tệp 20 MB. Gói sai khuôn thì server trả `PROTOCOL_ERROR` và đóng riêng kết nối đó; các client khác vẫn chạy.
  - Phiên đăng nhập gắn với kết nối: sau `LOGIN`, các gói sau trên cùng kết nối không phải gửi lại token.

### Đoạn 5. Demo Phần 0: phân hệ → chức năng → mô đun (5 phút)

- **Chiếu:** máy B, cửa sổ client bên trái, bảng trình diễn bên phải.
- **Làm:** bấm Bước tiếp 11 lần. Bước 1 gửi `HELP`. Mỗi bước sau mở màn hình một phân hệ, và bảng ghi chức năng, mô đun (tệp ở server và ở client) cùng lệnh socket.
- **Nói:**

| Bước | Ý chính |
|---|---|
| Gửi `HELP` | Lệnh đầu tiên chưa cần đăng nhập: server tự liệt kê 92 lệnh, nhóm theo 10 phân hệ. Chỉ vào khung **Nhật ký gói tin**: một gói `HELP` gửi đi, một gói kết quả 9 KB trả về. Chuyển nhanh sang máy A: console có thêm "Kết nối #1 từ <IP máy B>". |
| Xác thực | Đăng nhập bằng gói `LOGIN`: mật khẩu băm bcrypt, phiên gắn với kết nối. Menu của client hiện theo quyền của vai trò. |
| Nhập kho | Mô đun MOD-01, MOD-02: phiếu nhận đếm mù, đếm lại, nhập tồn, cất pallet. Tệp xử lý `handlers/inbound.py` ở server, `screens/inbound.py` ở client. |
| Xuất kho | MOD-03: cấp phát FEFO/FIFO, soạn, đóng gói, phiếu xuất. |
| Kiểm kê | MOD-05: khóa vị trí, đếm mù, điều chỉnh tồn sau duyệt. |
| Phê duyệt | MOD-07: hồ sơ lệch duyệt nhiều cấp D1 (thủ kho), D2 (quản lý), D3 (ban giám đốc). |
| Nhiệm vụ, Tồn kho, Tổng quan | Các phân hệ hỗ trợ: giao việc, số dư tồn theo vị trí và lô, chỉ số cho ban giám đốc. |
| Tích hợp ERP/TMS, Dữ liệu nguồn | Đăng nhập `admin`. ERP gửi chứng từ bằng **gói tệp JSON**; danh mục, người dùng, cấu hình kho. |

Câu chuyển đoạn: "Đó là cấu trúc phân hệ và mô đun. Bây giờ nhóm chạy luồng nghiệp vụ chính xuyên qua các phân hệ đó."

### Đoạn 6. Demo Phần 1–2: tổng quan, nhập kho có lệch (5 phút)

| Bước | Tài khoản | Nói trước khi bấm | Chỉ vào sau khi chạy |
|---|---|---|---|
| Xem Tổng quan | `bgd` | Ban giám đốc mở đầu ngày làm việc. | Cảnh báo 1 lô hết hạn, 1 lô cận hạn, SKU dưới tồn tối thiểu. |
| ERP gửi đơn mua | `admin` | ERP gửi PO dưới dạng **tệp JSON trong gói tệp**. | Nhật ký: `ERP_PUSH_PO` kèm `po-demo-001.json`; kết quả 201. |
| Mở phiếu nhận | `nv_nhan` | Nhân viên nhận hàng mở phiếu từ PO. | Phiếu **không hiện số lượng đặt**: đếm mù, tránh đếm theo giấy. |
| Ghi số đếm, chốt | `nv_nhan` | Đếm được 8 tốt, 1 hư, PO đặt 10. | Lệch, nên phiếu chuyển "Chờ thủ kho" duyệt. |
| Yêu cầu đếm lại | `thukho` | Thủ kho xem hồ sơ lệch, chưa duyệt mà yêu cầu đếm lại. | Hồ sơ mở lại để đếm lại. |
| Tự đếm lại | `nv_nhan` | Thử để chính người đếm trước đếm lại. | **Server chặn**: gói kết quả 409 `INBOUND_RECOUNT_SAME_COUNTER`. Quy tắc nghiệp vụ nằm ở server, client không qua mặt được. |
| Người khác đếm lại | `nv_nhan2` | Người thứ hai đếm lại, đủ 10. | Khớp PO, phiếu tự duyệt. |
| Hoàn tất nhập tồn | `nv_nhan` | | Tồn tăng, sinh pallet chờ cất, GRN vào hàng đợi gửi ERP. |
| Cất hàng | `nv_cat` | Hệ thống gợi ý vị trí trống phù hợp. | Pallet đã cất lên kệ. |

### Đoạn 7. Demo Phần 3: xuất kho (4 phút)

| Bước | Tài khoản | Nói | Chỉ vào |
|---|---|---|---|
| ERP gửi đơn xuất | `admin` | Lại một gói tệp: `so-demo-001.json`. | `ERP_PUSH_SO` + tệp, 201. |
| Cấp phát, giao soạn | `thukho` | Cấp phát **FEFO**: lô hết hạn trước xuất trước. Giao phiên soạn cho `nv_soan`. | Hàng được giữ cho đơn; đơn chuyển "Đang soạn". |
| Soạn hàng | `nv_soan` | Nhân viên soạn chỉ thấy phiên soạn được giao cho mình. | Xác nhận từng dòng; đơn đã soạn. |
| Đóng gói, lập phiếu xuất | `nv_dongoi` | Lập phiếu xuất thì hệ thống vận chuyển (TMS) cấp mã vận đơn. | Có phiếu xuất và mã vận đơn. |
| Xác nhận xuất | `nv_dongoi` | Tài xế ký nhận. | "Đã xuất kho", tồn bị trừ. |
| Chạy hàng đợi | `quanly` | Phiếu nhận và phiếu xuất gửi ngược về ERP. | Hàng đợi đồng bộ thành công. |
| Tổng quan | `bgd` | | Số phiếu đã nhận, đơn đã xuất trong ngày tăng. |

### Đoạn 8. Demo Phần 4: kiểm kê (3 phút)

| Bước | Tài khoản | Nói | Chỉ vào |
|---|---|---|---|
| Tạo phiếu kiểm kê | `thukho` | Kiểm kê vị trí `LOC-A02-04`. | Vị trí bị khóa trong lúc kiểm, không xuất nhập được. |
| Đếm mù | `nv_kiemke` | Nhân viên không thấy số sổ sách. | Ghi 37, sổ sách là 40: lệch 3, tạo hồ sơ duyệt. |
| Duyệt | `thukho` | Hồ sơ lệch kiểm kê đi qua cùng phân hệ Phê duyệt. | Hồ sơ đã duyệt. |
| Đóng phiếu | `thukho` | | Tồn điều chỉnh 40 → 37, vị trí mở khóa. |

### Đoạn 9. Kết thúc (2 phút)

- **Chiếu:** máy A, console server.
- **Nói:** console ghi lại toàn bộ khoảng 250 gói tin của buổi demo. Mỗi gói có tên lệnh, tài khoản, kết quả và thời gian xử lý, phần lớn dưới 50 ms.
- **Chiếu:** slide 7 (kiểm thử).
- **Nói:**
  - Bộ test có 320 test và chạy tự động trên CI mỗi lần gộp mã.
  - Có test kiểm tra rằng socket server không nạp FastAPI hay bất kỳ thư viện web nào.
  - Có test chạy trọn kịch bản demo vừa xem trên cửa sổ client thật.
- **Chiếu:** slide 8 (kết luận), tóm lại phần đã làm được và hướng phát triển.

### Đoạn 10. Hỏi đáp

- Để cửa sổ client trên máy B mở, sau khi trình diễn xong vẫn thao tác tay được, để trả lời bằng chính ứng dụng.
- Ví dụ khi giảng viên hỏi về gói tin: chọn một dòng trong **Nhật ký gói tin** để hiện nguyên văn gói gửi và gói nhận (mật khẩu, token đã được che).

---

## 4. Dàn ý slide

| Slide | Tiêu đề | Nội dung | Lấy từ báo cáo |
|---|---|---|---|
| 1 | Trang bìa | Tên đề tài, giảng viên hướng dẫn, nhóm | Trang bìa |
| 2 | Bài toán và phạm vi | Quy trình kho: nhập, cất, soạn, xuất, kiểm kê; phê duyệt lệch nhiều cấp; tích hợp ERP/TMS. 9 vai trò. 10 phân hệ. | Chương 1–3 |
| 3 | Yêu cầu của môn học | Bảng yêu cầu ↔ cách đáp ứng | Bảng 8.1 |
| 4 | Kiến trúc client – server | Sơ đồ máy A (server + PostgreSQL) và máy B (client desktop); TCP cổng 9000; không HTTP | Hình 8.1 |
| 5 | Khuôn gói tin | 4 byte độ dài + JSON + tệp; ba loại gói; giới hạn 8 MB / 20 MB | Hình 8.2, Bảng 8.3 (loại gói) |
| 6 | Xử lý gói tin và mã lỗi | Các bước server xử lý một gói; bảng mã lỗi tầng socket | Giải thuật 1, Bảng 8.4 (mã lỗi) |
| 7 | Kiểm thử | 320 test, CI; test không nạp thư viện web; test chạy trọn kịch bản trên client | Mục 8.6, Bảng 8.8 |
| 8 | Kết luận | Đã làm được (đối chiếu lại Bảng 8.1); hạn chế: chưa diễn tập nhiều máy, bản web chỉ để phát triển; hướng phát triển | Nhóm tự soạn (báo cáo chưa có mục kết luận riêng) |

Phần phân hệ, chức năng, mô đun và luồng chính **không cần slide riêng**: chế độ trình diễn đã hiện các nội dung này trên ứng dụng thật (Bảng 8.6 và Bảng 8.7, mục 8.5 của báo cáo).

---

## 5. Câu hỏi giảng viên có thể hỏi

| Câu hỏi | Ý trả lời |
|---|---|
| Ứng dụng có dùng HTTP hay API web ở đâu không? | Không. Server là `socketserver.ThreadingTCPServer`, client mở socket TCP trực tiếp. Test `test_socket_server_does_not_load_fastapi` kiểm tra rằng server không nạp FastAPI, Starlette hay Uvicorn. Bản web chỉ giữ lại để phát triển, không dùng trong demo. |
| Làm sao biết một gói tin kết thúc ở đâu? | 4 byte đầu ghi độ dài phần đầu JSON; phần đầu ghi kích thước tệp nếu có. Bên nhận đọc cho đủ số byte (`recv_exact`), không dựa vào một lần `recv`. |
| Gửi tệp như thế nào? | Phần đầu có `"file": {"name", "size"}`, ngay sau đó là đúng `size` byte nội dung. Demo: ERP gửi `po-demo-001.json` và `so-demo-001.json`. |
| Nhiều client cùng lúc thì sao? | Mỗi kết nối được phục vụ bởi một luồng riêng. Phiên đăng nhập gắn với từng kết nối, nên hai máy đăng nhập hai tài khoản không lẫn nhau. CSDL dùng `version_no` để phát hiện hai người sửa cùng một chứng từ (`VERSION_CONFLICT`). |
| Client gửi gói sai hoặc mất kết nối giữa chừng? | Gói sai khuôn: server trả `PROTOCOL_ERROR` và đóng riêng kết nối đó. Lỗi ngoài dự kiến: server trả 500, ghi chi tiết, luồng phục vụ không sập. Các client khác vẫn chạy bình thường. |
| Bảo mật mật khẩu? | Mật khẩu lưu dạng băm bcrypt. Nhật ký gói tin ở client che mật khẩu và token. Quyền kiểm tra ở server theo vai trò: lệnh không đủ quyền trả 403 `FORBIDDEN`. |
| Vì sao client không thấy số lượng đặt hay số sổ sách? | Đếm mù: nhân viên phải đếm thật. Server không gửi các số đó cho vai trò nhân viên, nên ẩn ngay từ dữ liệu chứ không chỉ ẩn trên giao diện. |
| Kiểm tra quy tắc nghiệp vụ ở đâu? | Ở server. Ví dụ trong demo: `nv_nhan` tự đếm lại bị server chặn với mã 409, dù nút trên client vẫn bấm được. |
| FEFO là gì? | First Expired, First Out: lô hết hạn sớm nhất xuất trước. Lô đã hết hạn không được cấp phát. |
| Kiểm thử thế nào? | 320 test (đơn vị, tích hợp, e2e), chạy tự động trên GitHub Actions khi gộp mã. Trong đó có test giao thức, test đối chiếu kết quả 9 vai trò và test chạy kịch bản trên cửa sổ client thật. |
| Phân công trong nhóm? | Theo bảng ở README và chương 7 của báo cáo: Bình (lõi, socket server, client desktop, tích hợp), Phước (nhập kho, kiểm kê), Cường (xuất kho), Hiếu (nhiệm vụ, phê duyệt). |

---

## 6. Khi có sự cố trong buổi trình bày

| Sự cố | Xử lý nhanh |
|---|---|
| Máy B không kết nối được máy A | Chuyển sang **một máy**: trên máy A mở cửa sổ PowerShell thứ hai, chạy `.\.venv\Scripts\python.exe -m desktop.trinh_dien`. Giải thích rằng client vẫn đi qua socket `127.0.0.1:9000`. |
| Một bước báo lỗi đỏ trên bảng | Bấm **Bước tiếp** để chạy lại. Vẫn lỗi thì bấm **Bỏ qua bước** và làm bước đó bằng tay trên cửa sổ client. |
| Mạng chậm, báo "Chờ quá 30 giây" | Mở lại trình diễn với `--cho 60`. Dữ liệu đã làm vẫn còn: bỏ qua các bước đã xong. |
| Server bị tắt giữa chừng | Bật lại bằng `.\.venv\Scripts\python.exe -m server.socket_app`, **không** chạy lại `chuan_bi_demo.ps1` (lệnh đó xóa dữ liệu). Trên client bấm Kết nối lại. |
| Hết giờ | Tích **Tự chạy** cho các bước còn lại, vừa chạy vừa tóm tắt. |
