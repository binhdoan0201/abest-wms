# Kịch bản thuyết trình theo luồng demo ABEST WMS

Tài liệu cho buổi trình bày trước giảng viên (TS. Đặng Hùng Vĩ). Đề tài: **Xây dựng hệ thống quản lý vật tư – thiết bị cho doanh nghiệp ABEST**. Bản dùng để demo: nhánh `develop` mới nhất (52 bước, có Phần 7); kiểm tra bằng mục 2.3.

Buổi trình bày **không dùng slide**. Mọi nội dung được chỉ ngay trên ứng dụng đang chạy:

- **Máy A:** socket server, bật kèm **màn hình theo dõi** (`-Gui`) có 3 tab log: *Kết nối & yêu cầu*, *Sự cố & CSDL*, *Hoạt động người dùng*. Console vẫn chạy phía sau. Dùng để nói về IP, socket, kết nối, từng gói tin đến và các sự cố server ghi lại.
- **Máy B:** cửa sổ client desktop, kèm bảng trình diễn bên phải. Bảng có 52 bước, chạy lần lượt theo thứ tự phân hệ → chức năng → mô đun → thao tác luồng chính → trường hợp xấu ngoài luồng → sự cố giao thức, mạng và CSDL → ngoại lệ client-server và tệp ERP. Khung **Nhật ký gói tin** ở cuối cửa sổ client dùng để giải thích giao thức: chọn một dòng là hiện nguyên văn gói gửi đi và gói nhận về.

Mỗi bước trong tài liệu có ba phần:

- **Màn hình:** cửa sổ đang lên máy chiếu.
- **Thao tác:** việc cần làm.
- **Lời nói:** câu gợi ý để nói. Không cần đọc thuộc, chỉ cần giữ đủ ý.

Tên bước trong tài liệu ghi đúng như trên bảng trình diễn. Cách dựng hai máy, cài đặt và xử lý sự cố nằm ở [huong-dan-demo-hai-may.md](huong-dan-demo-hai-may.md).

---

## 1. Tóm tắt buổi trình bày

| # | Đoạn | Bước trên bảng | Thời gian | Màn hình | Người nói (gợi ý) |
|---|---|---|---|---|---|
| 1 | Mở đầu: đề tài, nhóm, bài toán | | 2 phút | Máy B | Bình |
| 2 | Yêu cầu môn học, server: IP và socket | | 3 phút | Máy A | Bình |
| 3 | Kết nối đầu tiên và giao thức gói tin | 1 | 4 phút | Máy B, rồi máy A | Bình |
| 4 | Phân hệ → chức năng → mô đun | 2–11 | 5 phút | Máy B | Bình |
| 5 | Luồng chính: tổng quan, nhập kho có lệch | 12–20 | 6 phút | Máy B | Phước (nhập kho), Hiếu (phê duyệt) |
| 6 | Luồng chính: xuất kho | 21–27 | 4 phút | Máy B | Cường |
| 7 | Luồng chính: kiểm kê | 28–31 | 3 phút | Máy B | Phước (kiểm kê), Hiếu (phê duyệt) |
| 8 | Trường hợp xấu: khóa tài khoản, nhật ký hệ thống | 32–39 | 3 phút | Máy B | Bình |
| 9 | Sự cố: giao thức, mạng, CSDL | 40–45 | 4 phút | Máy A và máy B | Bình |
| 10 | Ngoại lệ client-server và tệp ERP | 46–52 | 4 phút | Máy B, rồi máy A | Bình (kết nối), Hiếu (duyệt trùng) |
| 11 | Kết thúc: nhật ký server, kiểm thử, kết luận | | 3 phút | Máy A | Bình |
| 12 | Hỏi đáp | | còn lại | Máy B | Cả nhóm |

- **Thời lượng:** khoảng 41 phút. Thiếu giờ thì tích **Tự chạy** ở đoạn 10.
- **Người nói:** chia theo mô đun mỗi người phụ trách trong README. Nhóm có thể đổi; người nói nên là người bấm F8.
- **Hết giờ:** tích **Tự chạy** trên bảng trình diễn, vừa chạy vừa tóm tắt.

**Cách chạy:**

- **Máy A** chỉ chạy server, không bấm gì.
- **Máy B** chạy trình diễn ở chế độ **từng bước**, với mọi tài khoản.
- **Mỗi lần bấm Bước tiếp (F8):** nói trước bước đó làm gì, bấm, chờ bảng hiện kết quả của bước, rồi chỉ vào kết quả.
- **Chỉ có một máy chiếu:** chuyển hình sang máy A ở đoạn 2, cuối đoạn 3 và đoạn 9.

---

## 2. Chuẩn bị

### 2.1. Chọn cách nối mạng

| | **Cách A: hotspot điện thoại** | **Cách B: Tailscale** |
|---|---|---|
| Khi nào dùng | Hai máy ngồi cạnh nhau, **khi trình bày trên lớp** | Hai máy ở hai nơi, khi diễn tập từ xa |
| Cần cài thêm | Không | Tailscale trên cả hai máy (làm từ hôm trước) |
| IP máy A | IP Wi-Fi, đổi mỗi lần đổi mạng; đọc trên console server | IP Tailscale `100.x.y.z`, cố định. Máy A hiện tại là `100.81.8.118` |
| Lệnh trình diễn trên máy B | `python -m desktop.trinh_dien --host <IP Wi-Fi máy A> --cham 2` | `python -m desktop.trinh_dien --host 100.81.8.118 --cho 60 --cham 2` |

Hai tham số trong lệnh trình diễn:

- **`--cham 2`:** chậm gấp đôi tốc độ mặc định, để người xem kịp thấy chữ được gõ và nút được bấm.
- **`--cho 60`:** cho mỗi bước chờ server tới 60 giây, dùng cho Tailscale vì chậm hơn. Tham số này không làm demo chậm đi.

Cách làm từng bước của hai cách, kể cả khi hai máy dùng hai tài khoản Tailscale, nằm ở mục 2 của [huong-dan-demo-hai-may.md](huong-dan-demo-hai-may.md).

### 2.2. Cài đặt hoặc cập nhật mã nguồn (làm hôm trước)

Bản dùng để thuyết trình là nhánh **`develop`** mới nhất. Bản này có Phần 6, Phần 7, 52 bước và thông báo lỗi tiếng Việt. Tag `v0.1.4-demo` là bản **cũ** (38 bước), đừng dùng. Nhánh mặc định khi clone là `main`, nên sau khi clone phải chuyển sang `develop`.

Mọi lệnh dưới đây gõ trong PowerShell, mỗi khung một lệnh.

**Máy A (máy server: Docker, CSDL, socket server).**

*Lần đầu*, cài Git, Python 3.12 và Docker Desktop, rồi mở PowerShell ở thư mục muốn đặt mã nguồn:

```powershell
git clone https://github.com/binhdoan0201/abest-wms.git
```
```powershell
cd abest-wms
```
```powershell
git checkout develop
```
```powershell
copy .env.example .env
```
```powershell
python -m venv .venv
```
```powershell
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt
```

Mở cổng 9000 trên tường lửa: xem mục 1.1 của [huong-dan-demo-hai-may.md](huong-dan-demo-hai-may.md). Lệnh này cần PowerShell quyền Administrator và chỉ làm một lần.

*Đã clone từ trước*, vào thư mục mã nguồn rồi lấy bản mới:

```powershell
cd D:\abest-wms
```
```powershell
git fetch origin
```
```powershell
git checkout develop
```
```powershell
git pull origin develop
```

- Nếu `git checkout develop` báo *Your local changes would be overwritten*, máy đang có tệp bị sửa tay. Chạy `git stash` rồi chạy lại hai lệnh cuối.
- Nếu đang ở tag cũ (Git báo *HEAD detached at v0.1.4-demo*), hai lệnh cuối sẽ đưa máy về `develop`.
- Sau khi lấy bản mới, máy A **phải** chạy lại `chuan_bi_demo.ps1 -Gui` (mục 2.6) để nạp lại CSDL. Bản mới thêm quyền xem Tổng quan cho admin; CSDL cũ chưa có quyền này.

**Máy B (máy client: chỉ cần Git và Python 3.12, không cần Docker, không cần `pip install`).**

*Lần đầu*, cài Python 3.12 từ python.org: giữ tùy chọn **tcl/tk and IDLE**, chọn **Add python.exe to PATH**. Sau đó:

```powershell
git clone https://github.com/binhdoan0201/abest-wms.git
```
```powershell
cd abest-wms
```
```powershell
git checkout develop
```

*Đã clone từ trước*:

```powershell
git fetch origin
```
```powershell
git checkout develop
```
```powershell
git pull origin develop
```

### 2.3. Kiểm tra hai máy đã đúng bản mới

Làm trên **cả hai máy**, trong thư mục mã nguồn, sau khi `git pull`. Có hai cách: gõ từng lệnh và đối chiếu, hoặc chạy công cụ kiểm tra tự động. Nên làm cả hai vào hôm trước; sáng hôm thuyết trình chỉ cần chạy công cụ.

**Cách 1: gõ từng lệnh**

| # | Lệnh | Kết quả đúng | Nếu sai |
|---|---|---|---|
| 1 | `git fetch origin` | Không báo lỗi (có thể không in gì) | Kiểm tra mạng Internet |
| 2 | `git status -sb` | Dòng đầu là `## develop...origin/develop`, **không** có chữ `[behind …]`; không có dòng ` M …` (tệp bị sửa) | `behind`: chạy `git pull origin develop`. Nhánh khác: `git checkout develop`. Có tệp bị sửa: `git stash` |
| 3 | `git log -1 --format="%h %ad %s" --date=short` | Commit mới nhất của `develop`, khớp với trang GitHub của repo (tab *Commits*, nhánh `develop`) | Chạy lại bước 1 và `git pull origin develop` |
| 4 | `git merge-base --is-ancestor 850ae6c HEAD; $?` | `True`: máy có bản Phần 7 (commit `850ae6c` nằm trong lịch sử) | `False`: máy đang ở bản cũ, `git pull origin develop` |
| 5 | `python -c "from desktop.trinh_dien import STEPS; print(len(STEPS))"` | `52` | Số khác (38, 45): bản cũ. Máy A dùng `.\.venv\Scripts\python.exe` thay cho `python` |
| 6 | `Test-Path docs\demo\socket\po-loi-du-lieu.json` | `True` | Bản cũ |
| 7 | `python --version` | `Python 3.12.x` | Cài Python 3.12 |

Hai máy phải ra **cùng một commit** ở lệnh 3. Khác commit thì máy nào cũ hơn chạy lại `git pull origin develop`.

**Cách 2: công cụ kiểm tra tự động**

Công cụ kiểm tra cả mã nguồn trên máy đang chạy lẫn server máy A, rồi in `[ĐẠT]` hoặc `[LỖI]` cho từng mục, kèm cách sửa (dòng `→`).

- **Trên máy A**, sau khi đã bật server bằng `chuan_bi_demo.ps1 -Gui`, mở **một cửa sổ PowerShell khác**:
  ```powershell
  .\.venv\Scripts\python.exe scripts\kiem_tra_ban_demo.py --host 127.0.0.1
  ```
- **Trên máy B**, khi đã cùng mạng với máy A (mục 2.4):
  ```powershell
  python scripts\kiem_tra_ban_demo.py --host <IP Wi-Fi máy A>
  ```
- **Chưa nối mạng** thì bỏ `--host`; công cụ chỉ kiểm tra mã nguồn:
  ```powershell
  python scripts\kiem_tra_ban_demo.py
  ```

Kết quả đúng (cổng client và commit có thể khác):

```text
== Mã nguồn trên máy này ==
       nhánh develop, commit 850ae6c 15/12/2026 09:30 Merge pull request #91 ...
[ĐẠT] Có bản Phần 7 (commit 850ae6c nằm trong lịch sử)
[ĐẠT] Không thiếu commit nào so với origin/develop (thiếu 0)
[ĐẠT] Không có tệp mã nguồn bị sửa tay
[ĐẠT] Python 3.12.8 (cần 3.12 trở lên)
[ĐẠT] Có Tkinter (cửa sổ client)
[ĐẠT] Kịch bản trình diễn có 52 bước (cần 52), Phần 0 đến Phần 7
[ĐẠT] Có tệp mẫu docs/demo/socket/po-loi-du-lieu.json

== Server 172.20.10.3:9000 ==
[ĐẠT] Kết nối TCP được (cổng client 54955)
[ĐẠT] PING trả 200
[ĐẠT] Server có 93 lệnh (cần 93)
[ĐẠT] Server chạy code mới: lỗi 422 bằng tiếng Việt (password: thiếu trường bắt buộc)
[ĐẠT] CSDL demo đã nạp lại sau khi cập nhật (admin xem được Tổng quan)
[ĐẠT] Dữ liệu demo còn mới (PO-DEMO-001 chưa được gửi)

Kết quả: mọi mục đạt, sẵn sàng demo.
```

Ý nghĩa các mục phần server:

| Mục báo `[LỖI]` | Nghĩa là | Cách sửa |
|---|---|---|
| Không kết nối được | Server chưa chạy, khác mạng, hoặc tường lửa máy A chặn cổng 9000 | Làm lại mục 2.4 từ bước 3 |
| Server có số lệnh khác 93, hoặc lỗi 422 không phải tiếng Việt | Máy A đã `git pull` nhưng **server vẫn chạy code cũ** | Máy A: Ctrl+C cửa sổ server, chạy lại `chuan_bi_demo.ps1 -Gui` |
| admin không xem được Tổng quan | **CSDL chưa nạp lại** sau khi cập nhật | Máy A: chạy lại `chuan_bi_demo.ps1 -Gui`, **không** thêm `-GiuDuLieu` |
| PO-DEMO-001 đã được gửi | Đã có người chạy demo (hoặc diễn tập) trên dữ liệu này; bước 12 sẽ báo trùng PO | Máy A: chạy lại `chuan_bi_demo.ps1 -Gui` |

Công cụ chỉ đọc dữ liệu: nó đăng nhập `admin`, xem Tổng quan và nhật ký đồng bộ, rồi đăng xuất. Chạy nhiều lần không làm thay đổi dữ liệu demo. Console server sẽ hiện các gói tin này; đó là bình thường.

### 2.4. Hai máy cùng một mạng Wi-Fi: từng bước tại lớp

Dùng một hotspot điện thoại riêng của nhóm (cách A ở mục 2.1). Wi-Fi của trường thường bật *cách ly thiết bị* (client isolation): hai máy cùng tên Wi-Fi vẫn không kết nối thẳng được với nhau.

1. **Bật hotspot.** iPhone: *Cài đặt → Điểm truy cập cá nhân*, bật *Cho phép người khác kết nối* và *Tối đa hóa tương thích*. Android: *Điểm truy cập di động*, băng tần 2,4 GHz nếu có lựa chọn. Cắm sạc cho điện thoại.

2. **Cho cả hai máy vào cùng hotspot**, rồi kiểm tra tên Wi-Fi trên từng máy:
   ```powershell
   netsh wlan show interfaces
   ```
   Dòng `SSID` của hai máy phải **giống nhau** và dòng `State` (Windows tiếng Việt có thể ghi *Trạng thái*) là `connected`. Tắt VPN (trừ Tailscale) trên cả hai máy.

3. **Máy A: lấy IP Wi-Fi.** Bật server trước (mục 2.6) rồi đọc IP trên thanh trạng thái của màn hình theo dõi (*Địa chỉ cho client*) hoặc dòng **"Địa chỉ kết nối"** trên console. Kiểm tra chéo bằng:
   ```powershell
   ipconfig
   ```
   Lấy dòng `IPv4 Address` trong mục **Wireless LAN adapter Wi-Fi**:
   - iPhone thường là `172.20.10.x`;
   - Android thường là `192.168.43.x` hoặc `10.x.x.x`.

   Bỏ qua các card ảo `vEthernet`, `VMware`, `VirtualBox` và `Tailscale`.

   **Lưu ý:** đổi Wi-Fi, hoặc tắt rồi bật hotspot, thì IP có thể đổi. Phải bật lại server để console in IP mới.

4. **Máy A: kiểm tra server đang nghe cổng 9000.**
   ```powershell
   Get-NetTCPConnection -LocalPort 9000 -State Listen
   ```
   Phải có một dòng `LocalAddress 0.0.0.0`. Kiểm tra thêm luật tường lửa:
   ```powershell
   Get-NetFirewallRule -DisplayName "ABEST WMS socket 9000" | Select-Object DisplayName, Enabled, Action, Profile
   ```
   Kết quả đúng: `Enabled True`, `Action Allow`. `Profile` là `Any` hoặc có `Public`. Mạng hotspot thường bị Windows xếp vào *Public*.

5. **Máy B: kiểm tra kết nối tới máy A.**
   ```powershell
   Test-NetConnection <IP Wi-Fi máy A> -Port 9000
   ```
   Phải ra `TcpTestSucceeded : True`. Dòng `PingSucceeded : False` có thể xuất hiện mà không sao: Windows chặn ping theo mặc định, còn demo chỉ cần cổng 9000.

6. **Máy B: kiểm tra đúng bản và server** (mục 2.3):
   ```powershell
   python scripts\kiem_tra_ban_demo.py --host <IP Wi-Fi máy A>
   ```
   Mọi dòng phải là `[ĐẠT]`.

7. **Máy B: mở trình diễn**, chưa bấm gì:
   ```powershell
   python -m desktop.trinh_dien --host <IP Wi-Fi máy A> --cham 2
   ```
   Thanh trạng thái client hiện *Đã kết nối server <IP>:9000*. Bên máy A, danh sách *Ai đang kết nối* hiện IP của máy B.

**Bước 5 ra `False`**, thử lần lượt:

| Kiểm tra | Cách làm |
|---|---|
| Server có chạy không | Trên máy A: `Test-NetConnection 127.0.0.1 -Port 9000`. Ra `False` thì bật lại server |
| Hai máy có cùng mạng không | So `SSID` ở bước 2 và IP ở bước 3: ba số đầu của IP hai máy thường giống nhau (ví dụ `172.20.10.3` và `172.20.10.5`) |
| Tường lửa có chặn không | Làm lại bước 4. Có hộp thoại Windows hỏi quyền mạng cho Python thì chọn **Allow**. Lỡ chọn chặn thì xóa luật chặn: mục 1.1 của [huong-dan-demo-hai-may.md](huong-dan-demo-hai-may.md) |
| Hotspot có cách ly thiết bị không | Đổi sang hotspot của điện thoại khác; hoặc dùng cách B (Tailscale) |

### 2.5. Hôm trước

- [ ] Hai máy đã ở nhánh `develop` mới nhất (mục 2.2), cùng một commit, và mọi mục phần mã nguồn của `scripts\kiem_tra_ban_demo.py` đều `[ĐẠT]` (mục 2.3).
- [ ] Máy A đã mở cổng 9000 và gỡ luật tường lửa chặn `python.exe` (mục 1.1 của hướng dẫn).
- [ ] **Nếu dùng cách B:** hai máy đã cài và đăng nhập Tailscale. Nếu khác tài khoản, máy A đã **Share** cho máy B và máy B đã **Accept**. Từ máy B, `Test-NetConnection 100.81.8.118 -Port 9000` ra `True`.
- [ ] Diễn tập trọn kịch bản một lần, có bấm giờ, bằng đúng cách nối mạng sẽ dùng.

### 2.6. Trước giờ trình bày 15 phút

**Bật server (máy A):**

- [ ] Mở Docker Desktop, mở PowerShell, rồi chạy:
  ```powershell
  cd D:\abest-wms
  ```
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\chuan_bi_demo.ps1 -Gui
  ```
  Đợi console hiện "Socket lắng nghe : 0.0.0.0:9000". Giữ cửa sổ này mở suốt buổi; muốn dừng thì Ctrl+C.

**Nối mạng, theo một trong hai cách:**

- [ ] **Cách A, cùng Wi-Fi (hotspot):** làm đủ 7 bước của mục 2.4. Nếu đổi Wi-Fi sau khi đã bật server, bật lại server (Ctrl+C, rồi chạy lại lệnh trên) để console in IP mới.
- [ ] **Cách B, Tailscale:**
  - [ ] Biểu tượng Tailscale ở khay hệ thống trên hai máy đều đang **Connected**.
  - [ ] Trên máy A, `& "C:\Program Files\Tailscale\tailscale.exe" status` liệt kê máy A với IP `100.81.8.118`.
  - [ ] Nếu ra `Logged out`, đăng nhập lại bằng `& "C:\Program Files\Tailscale\tailscale.exe" up`.

**Máy B:**

- [ ] Vào thư mục code: thư mục chứa `desktop`, `netproto`, `server`. Kiểm tra bằng:
  ```powershell
  Test-Path desktop\trinh_dien.py
  ```
  Phải ra `True`.
- [ ] Kiểm tra kết nối (Cách A: IP Wi-Fi máy A; Cách B: `100.81.8.118`):
  ```powershell
  Test-NetConnection <IP máy A> -Port 9000
  ```
  Phải ra `TcpTestSucceeded : True`.
- [ ] Chạy công cụ kiểm tra; mọi dòng phải `[ĐẠT]` (mục 2.3):
  ```powershell
  python scripts\kiem_tra_ban_demo.py --host <IP máy A>
  ```
- [ ] Mở sẵn trình diễn bằng lệnh ở bảng 2.1, chưa bấm gì. Ví dụ với cách A:
  ```powershell
  python -m desktop.trinh_dien --host <IP Wi-Fi máy A> --cham 2
  ```
  Bảng trình diễn tô vàng bước 1. Không tích "Tự chạy".

**Khác:**

- [ ] Mở sẵn báo cáo PDF (`docs/report/Bao_Cao_LTM.pdf`) ở chương 8, để giở khi giảng viên hỏi.

**Không** chạy lại `chuan_bi_demo.ps1` sau khi đã bắt đầu: lệnh này xóa dữ liệu đang có.

---

## 3. Kịch bản

### Đoạn 1. Mở đầu (2 phút)

**Màn hình:** máy B. Cửa sổ client chưa đăng nhập; bảng trình diễn "Demo ABEST WMS" bên phải.

**Lời nói:**

> Kính chào thầy. Nhóm em xin trình bày đề tài *Xây dựng hệ thống quản lý vật tư – thiết bị cho doanh nghiệp ABEST*.
>
> Nhóm có bốn thành viên:
> - Đoàn Duy Bình (nhóm trưởng): phần lõi, socket server, client desktop và tích hợp.
> - Mai Hữu Phước: nhập kho và kiểm kê.
> - Hồ Quốc Cường: xuất kho.
> - Nguyễn Đức Hiếu: nhiệm vụ và phê duyệt.
>
> Bài toán là quản lý kho của ABEST:
> - nhận hàng theo đơn mua từ hệ thống ERP, cất lên kệ;
> - soạn và xuất hàng theo đơn bán, giao cho bên vận chuyển;
> - định kỳ kiểm kê.
>
> Mọi chênh lệch số lượng đều phải qua phê duyệt nhiều cấp. Hệ thống có 9 vai trò, từ nhân viên kho đến ban giám đốc, chia thành 10 phân hệ.
>
> Nhóm sẽ trình bày theo thứ tự thầy yêu cầu:
> 1. ứng dụng client – server;
> 2. các phân hệ, chức năng và mô đun;
> 3. cuối cùng là thao tác luồng chính.
>
> Toàn bộ phần trình bày chạy trên ứng dụng thật, không dùng slide.

### Đoạn 2. Yêu cầu môn học, server: IP và socket (3 phút)

**Màn hình:** máy A, cửa sổ console server.

**Thao tác:** chỉ lần lượt vào từng dòng đầu của console.

**Lời nói:**

> Đề tài đáp ứng bốn yêu cầu của môn học:
> 1. ứng dụng client – server đứng riêng;
> 2. server hiển thị IP và socket;
> 3. server nhận gói tin chuỗi hoặc tệp, xử lý rồi trả kết quả về client;
> 4. tuyệt đối không dùng giao thức web HTTP, HTTPS, API hay microservice.
>
> Đây là máy A, máy chủ, đang chạy socket server viết bằng Python. Server dùng `socketserver.ThreadingTCPServer`: mỗi client kết nối vào được phục vụ bởi một luồng riêng. Chỉ server được đọc và ghi cơ sở dữ liệu PostgreSQL; client không bao giờ kết nối thẳng tới cơ sở dữ liệu.
>
> Trên console:
> - Dòng **"Socket lắng nghe 0.0.0.0:9000"**: server mở socket TCP ở cổng 9000, nhận kết nối trên mọi card mạng.
> - Dòng **"Địa chỉ kết nối"**: các IP của máy. Máy B kết nối vào bằng IP card Wi-Fi khi hai máy chung hotspot, hoặc bằng IP Tailscale bắt đầu bằng `100.` khi hai máy khác mạng.
> - Dòng **"Số lệnh hỗ trợ: 93"**: server xử lý 93 lệnh.
>
> Từ giờ, mỗi kết nối và mỗi gói tin đến đều được ghi thêm một dòng ở đây.

### Đoạn 3. Kết nối đầu tiên và giao thức gói tin (4 phút): bước 1

**Màn hình:** máy B.

**Lời nói trước khi bấm:**

> Bên phải là bảng trình diễn: kịch bản demo chạy trên chính client này. Mỗi bước, bảng tự đăng nhập đúng vai trò, bấm nút và điền hộp thoại như người dùng, và mọi thao tác đều đi qua socket tới máy A.
>
> Bước đầu tiên, client gửi lệnh `HELP`, lệnh duy nhất không cần đăng nhập, để hỏi server có những lệnh gì.

**Thao tác:** bấm F8 (bước 1, *Gửi HELP: server liệt kê lệnh theo phân hệ*). Bảng hiện "Server hỗ trợ 93 lệnh" kèm số lệnh từng phân hệ. Sau đó chọn dòng `HELP` trong khung **Nhật ký gói tin**.

**Lời nói, chỉ vào khung bên phải nhật ký:**

> Đây là nguyên văn hai gói tin.
>
> Trên TCP, dữ liệu là một luồng byte liên tục, không giữ ranh giới gói. Vì vậy nhóm tự định nghĩa khuôn gói tin, gồm ba phần:
> 1. **4 byte đầu** ghi độ dài phần đầu, theo thứ tự big-endian;
> 2. **phần đầu** là một đối tượng JSON mã hóa UTF-8, như thầy thấy ở đây: phiên bản `v`, số thứ tự `id`, tên lệnh `cmd` và dữ liệu `data`;
> 3. **nội dung tệp**, chỉ có khi gói gửi kèm tệp.
>
> Bên nhận đọc đủ 4 byte để biết độ dài, rồi đọc cho đủ số byte đó. Không giả định rằng một lần `recv` sẽ nhận trọn một gói.
>
> Gói trả về có `ok`, mã trạng thái `status` và dữ liệu, ở đây là danh sách 93 lệnh. `id` của gói trả về trùng với gói gửi, để client ghép đúng câu trả lời.
>
> Giới hạn: phần đầu tối đa 8 MB, tệp tối đa 20 MB. Gói sai khuôn thì server trả mã `PROTOCOL_ERROR` và đóng riêng kết nối đó; các client khác vẫn chạy bình thường.

**Thao tác:** chuyển hình sang máy A.

> Bên máy A, console vừa ghi thêm hai dòng:
> - "Kết nối #1 từ" kèm IP của máy B;
> - gói `HELP`: kích thước gói đến, chưa đăng nhập, kết quả 200 OK, thời gian xử lý.

### Đoạn 4. Phân hệ → chức năng → mô đun (5 phút): bước 2–11

**Màn hình:** máy B. Mỗi bước mở màn hình của một phân hệ. Khung mô tả trên bảng ghi bốn dòng:
- chức năng;
- mô đun, kèm tệp xử lý ở server và màn hình ở client;
- lệnh socket của phân hệ, lấy từ kết quả `HELP` vừa nhận.

**Thao tác:** mỗi bước, bấm F8 rồi đọc chậm khung mô tả.

| Bước | Lời nói |
|---|---|
| 2. Phân hệ Xác thực | "Bảng tự đăng nhập bằng tài khoản thủ kho, qua gói `LOGIN`. Mật khẩu lưu dạng băm bcrypt. Sau khi đăng nhập, phiên gắn với kết nối socket, nên các gói sau không phải gửi lại mật khẩu hay token. Menu trên client hiện theo quyền của vai trò thủ kho. Trong nhật ký, mật khẩu đã được che bằng dấu sao. Phân hệ còn khóa tài khoản khi sai mật khẩu nhiều lần và lệnh `AUDIT_LIST` xem nhật ký; phần 5 sẽ chạy thử." |
| 3. Phân hệ Nhập kho | "Mô đun MOD-01 và MOD-02. Chức năng: mở phiếu nhận từ PO, đếm mù, chốt đếm, đếm lại khi lệch, nhập tồn, gợi ý vị trí và cất pallet. Ở server, tệp xử lý là `handlers/inbound.py`; ở client, màn hình là `screens/inbound.py`. Phân hệ có 12 lệnh socket, như trên bảng." |
| 4. Phân hệ Xuất kho | "MOD-03, 11 lệnh: cấp phát tồn theo FEFO hoặc FIFO, phiên soạn hàng, xác nhận soạn, xử lý ngoại lệ khi soạn, đóng gói và lập phiếu xuất." |
| 5. Phân hệ Kiểm kê | "MOD-05: lập phiếu kiểm kê, khóa vị trí trong lúc kiểm, đếm mù, rồi điều chỉnh tồn sau khi chênh lệch được duyệt." |
| 6. Phân hệ Phê duyệt | "MOD-07: hồ sơ chênh lệch đi qua tối đa ba cấp duyệt: D1 thủ kho, D2 quản lý, D3 ban giám đốc. Người duyệt có thể duyệt, yêu cầu đếm lại, chuyển lên cấp trên hoặc từ chối." |
| 7. Phân hệ Nhiệm vụ | "MOD-06: danh sách việc của tôi và của toàn kho, giao việc, nhận việc, đổi mức ưu tiên. Đây là phân hệ hỗ trợ cho nhập, xuất và kiểm kê." |
| 8. Phân hệ Tồn kho | "Số dư tồn theo mã hàng, vị trí, lô và hạn dùng; lịch sử giao dịch kho; danh sách pallet." |
| 9. Phân hệ Tổng quan | "MOD-09: số liệu nhiệm vụ, tồn kho, đơn hàng và cảnh báo lô sắp hết hạn. Màn này cần quyền `QL-8.1`: thủ kho, quản lý, ban giám đốc và admin đều xem được, cùng một màn hình và số liệu. Admin chỉ được xem Tổng quan; các màn nghiệp vụ khác của admin vẫn bị chặn. Nhân viên không có quyền này, server trả mã 403. Phân quyền được kiểm ở server." |
| 10. Phân hệ Tích hợp ERP/TMS | "Bảng đăng nhập lại bằng tài khoản admin. MOD-11: ERP gửi đơn mua, đơn bán sang kho bằng **gói tệp JSON**. Kho gửi phiếu nhận, phiếu xuất ngược lại ERP qua hàng đợi đồng bộ. Hệ thống vận chuyển TMS cấp mã vận đơn. ERP và TMS trong demo là bản giả lập." |
| 11. Phân hệ Dữ liệu nguồn | "MOD-10, 18 lệnh: 11 danh mục như kho, khu, vị trí, mã hàng, nhà cung cấp, khách hàng; cấu hình kho và người dùng. Tổng cộng 10 phân hệ và 93 lệnh." |

**Câu chuyển đoạn:**

> Đó là cấu trúc phân hệ, chức năng và mô đun. Bây giờ nhóm chạy luồng nghiệp vụ chính, đi xuyên qua các phân hệ đó, mỗi bước là một vai trò khác nhau.

### Đoạn 5. Luồng chính: tổng quan, nhập kho có lệch (6 phút): bước 12–20

| Bước | Lời nói trước khi bấm | Sau khi chạy, chỉ vào và nói |
|---|---|---|
| 12. Xem Tổng quan (`bgd`) | "Ngày làm việc bắt đầu: ban giám đốc mở màn Tổng quan." | "Hệ thống cảnh báo một lô đã hết hạn, một lô cận hạn và các mã hàng dưới tồn tối thiểu." |
| 13. ERP gửi đơn mua (`admin`) | "ERP gửi đơn mua PO-DEMO-001 sang kho. Đây là **gói tệp**: phần đầu gói ghi tên và kích thước tệp, ngay sau đó là nội dung tệp `po-demo-001.json`." | Chọn dòng `ERP_PUSH_PO` trong nhật ký: "Phần đầu gói có khóa `file`, kèm tên tệp. Server đọc tệp, tạo đơn mua và trả mã 201: đã tạo." |
| 14. Mở phiếu nhận hàng (`nv_nhan`) | "Nhân viên nhận hàng mở phiếu nhận từ PO này." | "Phiếu **không hiện số lượng đặt**: đây là đếm mù, để nhân viên đếm thật chứ không chép theo giấy. Server không gửi con số này cho vai trò nhân viên, nên nó bị ẩn ngay từ dữ liệu chứ không chỉ trên giao diện." |
| 15. Ghi số đếm: tốt 8, hư 1 → Chốt đếm (`nv_nhan`) | "PO đặt 10, nhân viên đếm được 8 cái tốt và 1 cái hư do vận chuyển." | "Số đếm lệch PO, nên phiếu không nhập kho ngay mà chuyển sang chờ thủ kho duyệt." |
| 16. Phê duyệt → Yêu cầu đếm lại (`thukho`) | "Thủ kho mở hồ sơ lệch. Chưa duyệt, thủ kho yêu cầu đếm lại." | "Hồ sơ mở lại để đếm lại." |
| 17. Thử tự đếm lại phiếu của mình (`nv_nhan`) | "Giả sử chính người đếm lần đầu tự đếm lại." | Chọn dòng `GRN_RECOUNT` có mã 409: "**Server chặn**, trả mã 409 `INBOUND_RECOUNT_SAME_COUNTER`: người đếm lại phải khác người đếm trước. Nút trên client vẫn bấm được, nhưng quy tắc nằm ở server, nên client không vượt qua được. Đây cũng là một gói kết quả báo lỗi: `ok` bằng false, kèm mã và thông báo lỗi." |
| 18. Đếm lại: tốt 10, hư 0 (`nv_nhan2`) | "Một nhân viên khác đếm lại." | "Đủ 10, khớp PO, nên phiếu tự được duyệt." |
| 19. Hoàn tất nhập tồn (`nv_nhan`) | "Nhân viên hoàn tất phiếu." | "Tồn kho tăng, hệ thống tạo pallet chờ cất, và phiếu nhận được đưa vào hàng đợi gửi ERP." |
| 20. Cất pallet vào vị trí gợi ý (`nv_cat`) | "Nhân viên cất hàng nhận pallet. Hệ thống gợi ý vị trí trống phù hợp." | "Pallet đã nằm trên kệ. Luồng nhập kho xong." |

### Đoạn 6. Luồng chính: xuất kho (4 phút): bước 21–27

| Bước | Lời nói trước khi bấm | Sau khi chạy, chỉ vào và nói |
|---|---|---|
| 21. ERP gửi đơn xuất (`admin`) | "ERP gửi đơn bán SO-DEMO-001, cũng là một gói tệp: `so-demo-001.json`." | "Server nhận đơn, mã 201." |
| 22. Cấp phát tồn (FEFO) → Giao soạn hàng (`thukho`) | "Thủ kho cấp phát tồn theo **FEFO**: lô hết hạn sớm nhất xuất trước, và lô đã hết hạn không được cấp. Sau đó giao phiên soạn hàng cho nhân viên soạn." | "Hàng đã được giữ cho đơn; đơn chuyển sang đang soạn." |
| 23. Xác nhận soạn từng dòng (`nv_soan`) | "Nhân viên soạn chỉ thấy các phiên soạn được giao cho mình." | "Từng dòng đã xác nhận, đơn soạn xong." |
| 24. Đóng gói → Lập phiếu xuất (`nv_dongoi`) | "Nhân viên đóng gói ghi khối lượng kiện và lập phiếu xuất." | "Khi lập phiếu xuất, hệ thống vận chuyển TMS cấp mã vận đơn." |
| 25. Xác nhận xuất, tài xế ký nhận (`nv_dongoi`) | "Tài xế đến nhận hàng." | "Đơn đã xuất kho, tồn bị trừ." |
| 26. Chạy hàng đợi gửi ERP (`quanly`) | "Quản lý chạy hàng đợi đồng bộ." | "Phiếu nhận ở Phần 2 và phiếu xuất vừa rồi đã gửi ngược về ERP." |
| 27. Tổng quan → Làm mới (`bgd`) | "Ban giám đốc xem lại cuối ngày." | "Số phiếu nhận và số đơn xuất trong ngày đã tăng, đúng những gì vừa làm." |

### Đoạn 7. Luồng chính: kiểm kê (3 phút): bước 28–31

| Bước | Lời nói trước khi bấm | Sau khi chạy, chỉ vào và nói |
|---|---|---|
| 28. Tạo phiếu kiểm kê vị trí LOC-A02-04 (`thukho`) | "Thủ kho lập phiếu kiểm kê một vị trí." | "Vị trí bị khóa trong lúc kiểm, không nhập hay xuất được, để số liệu không thay đổi khi đang đếm." |
| 29. Đếm mù: ghi 37 (`nv_kiemke`) | "Nhân viên kiểm kê không thấy số trên sổ sách, chỉ ghi số đếm được: 37." | "Sổ sách là 40, lệch 3, nên hệ thống tự tạo hồ sơ chênh lệch chờ duyệt." |
| 30. Phê duyệt hồ sơ kiểm kê (`thukho`) | "Hồ sơ lệch kiểm kê đi qua cùng phân hệ Phê duyệt như phần nhập kho." | "Hồ sơ đã duyệt." |
| 31. Đóng phiếu kiểm kê (`thukho`) | "Thủ kho đóng phiếu." | "Tồn được điều chỉnh từ 40 xuống 37, vị trí mở khóa. Luồng chính xong." |

**Câu chuyển đoạn:**

> Luồng chính chạy trơn tru. Phần cuối nhóm thử các trường hợp xấu: người dùng nhập sai mật khẩu, kẻ lạ dò tài khoản. Câu hỏi là hệ thống có chặn và **có ghi lại** hay không.

### Đoạn 8. Trường hợp xấu: khóa tài khoản, nhật ký hệ thống (3 phút): bước 32–39

**Màn hình:** máy B. Bốn bước đầu diễn ra trên màn đăng nhập; chỉ vào thông báo đỏ dưới nút *Đăng nhập* và dòng `LOGIN` mới trong **Nhật ký gói tin** (kết quả 401 hoặc 403).

| Bước | Lời nói trước khi bấm | Sau khi chạy, chỉ vào và nói |
|---|---|---|
| 32. nv_kiemke gõ sai mật khẩu | "Nhân viên kiểm kê gõ nhầm mật khẩu." | "Server từ chối, mã 401, và báo còn 4 lần thử. Bộ đếm lần sai nằm ở server, trong cột `failed_login_attempts`, nên đổi máy hay mở lại client cũng không đếm lại từ đầu." |
| 33. Gõ sai tiếp đến khi bị khóa | "Giả sử có người đoán mật khẩu, gõ sai liên tục." | "Lần sai thứ 5, server chuyển tài khoản sang **Đã khóa**, mã 403. Ngưỡng 5 là cấu hình của server." |
| 34. Gõ đúng mật khẩu khi đã bị khóa | "Bây giờ gõ đúng mật khẩu." | "Vẫn bị chặn: tài khoản đã khóa thì mật khẩu đúng cũng không vào được, phải nhờ quản trị viên. Đoán trúng mật khẩu sau khi đã khóa cũng vô ích." |
| 35. Đăng nhập bằng tài khoản không tồn tại «khach_la» | "Một người lạ thử một tên không có trong hệ thống." | "Thông báo giống hệt trường hợp sai mật khẩu, kể cả dòng 'Còn 4 lần thử'. Server đếm cả tên lạ, nên kẻ dò không so được phản hồi để biết tên nào có thật." |
| 36. Dữ liệu nguồn → Nhật ký hệ thống: lọc lỗi đăng nhập (`admin`) | "Câu hỏi quan trọng: những lần thất bại vừa rồi có được ghi lại không? Quản trị viên mở **Nhật ký hệ thống**." | "Mỗi lần thất bại là một dòng: giờ, tài khoản, IP máy gửi, lần sai thứ mấy trên 5. Dòng đỏ *Khóa tài khoản* do **Hệ thống** tự thực hiện. Cả tên lạ `khach_la` cũng được ghi. Lỗi trả về client nhưng nhật ký vẫn được lưu: server ghi nhật ký này trong một giao dịch riêng, không bị hủy theo gói lỗi. Dữ liệu lấy qua lệnh `AUDIT_LIST`, chỉ admin dùng được." |
| 37. Người dùng → chọn nv_kiemke → Mở khóa tài khoản (`admin`) | "Ở tab Người dùng, `nv_kiemke` hiện đỏ, trạng thái *Đã khóa*, sai mật khẩu 5. Quản trị viên xác minh rồi mở khóa." | "Trạng thái về *Đang hoạt động*, đếm lần sai về 0. Thao tác mở khóa cũng được ghi vào nhật ký, kèm tên admin." |
| 38. Tổng quan → Làm mới (`admin`) | "Quản trị viên cũng cần theo dõi tình hình kho." | "Admin thấy cùng số liệu như ban giám đốc, nhờ quyền `QL-8.1` chỉ để xem. Các màn nghiệp vụ khác của admin vẫn bị chặn: không xem tồn chi tiết, không duyệt, không nhập xuất. Tách quản trị hệ thống khỏi nghiệp vụ kho." |
| 39. Đăng nhập lại bằng mật khẩu đúng (`nv_kiemke`) | "Nhân viên đăng nhập lại." | "Vào được bình thường." |

### Đoạn 9. Sự cố: giao thức, mạng, CSDL (4 phút): bước 40–45

**Màn hình:** chuyển qua lại giữa máy B (client) và máy A (**màn hình theo dõi server**, tab *Sự cố & CSDL*). Mỗi bước, cho thầy thấy cả hai phía: client nhận lỗi gì, server ghi lại gì.

**Thao tác:** bước 44 và 45 tắt/bật CSDL bằng Docker trên máy A. Máy B chạy mọi bước thì bảng trình diễn hiện lệnh cần gõ: gõ `docker stop abest-wms-postgres` (bước 44) hoặc `docker start abest-wms-postgres` (bước 45) vào PowerShell máy A, đợi lệnh xong rồi bấm **Bước tiếp**.

**Lời nói mở đoạn:**

> Đoạn trước là lỗi của người dùng. Đoạn này nhóm cố tình gây sự cố thật ở ba tầng: gói tin, đường mạng và cơ sở dữ liệu. Yêu cầu là server không được sập, client nhận thông báo rõ ràng, và mọi sự cố đều được ghi lại.

| Bước | Lời nói trước khi bấm | Sau khi chạy, chỉ vào và nói |
|---|---|---|
| 40. Gọi lệnh không đủ quyền, lệnh không tồn tại, lệnh thiếu tham số (`thukho`, máy A) | "Thủ kho gửi ba gói sai: một lệnh chỉ admin được dùng, một lệnh không có, một lệnh thiếu tham số." | "Ba mã lỗi khác nhau: **403** `FORBIDDEN`, **404** `UNKNOWN_COMMAND`, **422** `VALIDATION_ERROR`, mỗi mã kèm thông báo tiếng Việt. Kết nối vẫn mở; khung **Nhật ký gói tin** ghi đủ ba lượt." |
| 41. Một chương trình lạ gửi gói tin rác vào cổng server (máy B) | "Giả sử có một chương trình không đúng giao thức kết nối vào cổng 9000 và gửi dữ liệu linh tinh." | "Server đọc 4 byte độ dài, thấy phần đầu không phải JSON, trả **`PROTOCOL_ERROR`** rồi đóng riêng kết nối đó. Client đang dùng vẫn chạy (gói `PING` trả 200). Trên máy A, tab *Sự cố & CSDL* thêm dòng **Gói tin sai khuôn dạng**." |
| 42. Mạng của client bị đứt đột ngột (máy B) | "Bây giờ giả lập rút dây mạng: kết nối bị cắt ngang, không chào tạm biệt." | "Client phát hiện **mất kết nối**, quay về màn *Kết nối*, không văng. Máy A ghi **Client ngắt kết nối đột ngột** (`ConnectionResetError`), cổng client của kết nối đó; các client khác không bị ảnh hưởng." |
| 43. Bấm Kết nối lại, nv_soan đăng nhập (máy B) | "Người dùng bấm *Kết nối* lại." | "Một kết nối TCP mới, cổng client mới, đăng nhập và làm việc tiếp. Máy A hiện thêm dòng kết nối mới." |
| 44. Tắt CSDL (`docker stop abest-wms-postgres`) → Tổng quan → Làm mới (`thukho`, máy A) | "Sự cố nặng nhất: máy chủ cơ sở dữ liệu tắt. Nhóm dừng hẳn container PostgreSQL." | "Thủ kho bấm *Làm mới*: client nhận **503 `DB_UNAVAILABLE`**, chữ đỏ 'Máy chủ CSDL không phản hồi… Thao tác chưa được ghi, dữ liệu không thay đổi'. Socket server **không sập**, vẫn trả lời. Tab *Sự cố & CSDL* ghi lỗi CSDL, giải thích chuyện gì xảy ra và nên làm gì." |
| 45. Bật lại CSDL (`docker start`) → Làm mới (`thukho`, máy A) | "Bật lại CSDL." | "Bấm *Làm mới*: chạy bình thường, **không cần khởi động lại server hay client**. Server tự kết nối lại CSDL. Dữ liệu còn nguyên vì nằm trong volume Docker." |

### Đoạn 10. Ngoại lệ client-server và tệp ERP (4 phút): bước 46–52

**Màn hình:** máy B ở bước 46–48 (kết nối), máy A ở bước 49–52 (nhiều máy cùng sửa, tệp ERP). Vẫn chỉ cho thầy cả hai phía: client báo gì, màn hình theo dõi server ghi gì.

**Thao tác:** không cần làm tay. Ở bước 49 và 50, "máy khác" là một kết nối socket thứ hai do bảng trình diễn tự mở, đăng nhập cùng tài khoản; console server hiện thêm một kết nối mới đúng lúc đó.

**Lời nói mở đoạn:**

> Đoạn cuối là những ngoại lệ chỉ có ở ứng dụng client-server: phiên gắn với kết nối, client không tìm thấy server, nhiều máy cùng sửa một chứng từ, và tệp gửi lên bị trùng hoặc sai.

| Bước | Lời nói trước khi bấm | Sau khi chạy, chỉ vào và nói |
|---|---|---|
| 46. Đăng xuất rồi vẫn gửi lệnh trên kết nối cũ (máy B) | "Người dùng đăng xuất nhưng chương trình vẫn gửi lệnh trên kết nối cũ." | "Kết nối TCP vẫn mở, nhưng phiên đăng nhập gắn với kết nối đã bị xóa: hai lệnh nhận **401 `AUTH_REQUIRED`**. Hệ thống không dùng token; server biết ai đang dùng nhờ chính kết nối, nên đăng xuất là hết quyền ngay." |
| 47. Ngắt kết nối, kết nối tới địa chỉ không có server (máy B) | "Gõ nhầm địa chỉ, hoặc server chưa bật." | "Client báo **Không kết nối được … máy đích từ chối kết nối, server chưa chạy hoặc sai cổng**, vẫn ở màn *Kết nối*, không treo, không văng." |
| 48. Sửa lại địa chỉ server, kết nối, nv_soan đăng nhập (máy B) | "Sửa lại địa chỉ đúng." | "Kết nối lại được ngay; máy A hiện dòng kết nối mới." |
| 49. Hai máy cùng đổi ưu tiên một nhiệm vụ (`thukho`, máy A) | "Hai máy cùng mở một nhiệm vụ. Máy kia đổi ưu tiên thành Khẩn và lưu trước; máy này đổi thành Cao và lưu sau." | "Máy lưu sau nhận **409 `VERSION_CONFLICT`**: mỗi chứng từ có số phiên bản `version_no`, lưu với phiên bản cũ thì bị chặn, nên không ai ghi đè ai. Tải lại thấy phiên bản mới rồi sửa thì được. Nhiệm vụ thử được hủy ngay sau đó." |
| 50. Hai máy cùng xử lý một hồ sơ duyệt (`quanly`, máy A) | "Thủ kho đề xuất giảm 1 đơn vị tồn. Quản lý mở hồ sơ trên máy này; trên máy kia, cùng quản lý đó đã từ chối trước." | "Bấm *Duyệt*: hộp thoại báo **409 `VERSION_CONFLICT`**, hồ sơ đã được người khác cập nhật. Hồ sơ không bị xử lý hai lần, tồn kho không bị điều chỉnh; *Làm mới* thì hồ sơ rời hàng chờ." |
| 51. Tích hợp ERP: gửi lại tệp `po-demo-001.json` (`admin`, máy A) | "ERP gửi lại một đơn mua đã gửi ở bước đầu." | "Server từ chối **`INBOUND_PO_DUPLICATE`: Số PO đã tồn tại**, không tạo phiếu thứ hai. Nhật ký đồng bộ vẫn ghi lần nhận lỗi để đối soát với ERP." |
| 52. Tích hợp ERP: gửi tệp `po-loi-du-lieu.json` (`admin`, máy A) | "Tệp này thiếu mã kho, có dòng số lượng âm, có dòng thiếu đơn vị tính." | "Server kiểm tra tệp trước khi ghi, trả **422 `VALIDATION_ERROR`** kèm **từng trường sai** bằng tiếng Việt, ví dụ `lines.0.qty_ordered: phải lớn hơn 0`. Không có gì được ghi vào kho. Bảng báo **Hết luồng demo**." |

### Đoạn 11. Kết thúc (3 phút)

**Màn hình:** máy A, màn hình theo dõi server: tab *Kết nối & yêu cầu* (cuộn lên cho thấy các dòng gói tin), tab *Sự cố & CSDL* (các sự cố vừa gây ở đoạn 9 và 10), tab *Hoạt động người dùng*.

**Lời nói:**

> Console ghi lại khoảng 250 gói tin của buổi demo vừa rồi, đồng thời lưu vào file nhật ký trong thư mục `logs`. Mỗi dòng có tên lệnh, kích thước gói, tài khoản, kết quả và thời gian xử lý. Phần lớn các gói được xử lý dưới 50 mili giây; đăng nhập lâu hơn vì phải kiểm mật khẩu bcrypt.
>
> Về kiểm thử:
> - Dự án có 342 test, chạy tự động trên GitHub Actions mỗi khi gộp mã.
> - Một test nạp socket server trong tiến trình riêng và kiểm tra rằng không có thư viện web nào được nạp: không FastAPI, không Starlette, không Uvicorn.
> - Một test chạy trọn kịch bản 52 bước thầy vừa xem, trên cửa sổ client thật (CSDL tắt/bật được giả lập trong test).
>
> Tóm lại, nhóm đã xây dựng:
> - một socket server tự định nghĩa giao thức gói tin trên TCP, nhận cả gói chuỗi lẫn gói tệp;
> - một client desktop chỉ nói chuyện với server qua socket;
> - 10 phân hệ nghiệp vụ kho với 93 lệnh, có khóa tài khoản khi sai mật khẩu và nhật ký kiểm toán.
>
> Hạn chế:
> - mới diễn tập trên hai máy;
> - kho mã còn giữ một bản giao diện web dùng trong giai đoạn đầu để phát triển nghiệp vụ, không thuộc ứng dụng nộp.
>
> Hướng phát triển: [nhóm điền].
>
> Nhóm em xin cảm ơn thầy và sẵn sàng trả lời câu hỏi.

### Đoạn 12. Hỏi đáp

- **Màn hình:** máy B. Sau bước 52, cửa sổ client vẫn mở và thao tác tay được, nên có thể trả lời bằng chính ứng dụng.
- **Câu hỏi về gói tin:** chọn dòng tương ứng trong Nhật ký gói tin.
- **Câu hỏi về thiết kế:** giở báo cáo chương 8.

---

## 4. Câu hỏi giảng viên có thể hỏi

| Câu hỏi | Ý trả lời |
|---|---|
| Ứng dụng có dùng HTTP hay API web ở đâu không? | Không. Server là `socketserver.ThreadingTCPServer`, client mở socket TCP trực tiếp. Test `test_socket_server_does_not_load_fastapi` kiểm tra rằng server không nạp FastAPI, Starlette hay Uvicorn. Bản web chỉ giữ lại để phát triển, không dùng trong demo. |
| Làm sao biết một gói tin kết thúc ở đâu? | 4 byte đầu ghi độ dài phần đầu JSON; phần đầu ghi kích thước tệp nếu có. Bên nhận đọc cho đủ số byte (`recv_exact`), không dựa vào một lần `recv`. |
| Gửi tệp như thế nào? | Phần đầu có `"file": {"name", "size"}`, ngay sau đó là đúng `size` byte nội dung. Trong demo, ERP gửi `po-demo-001.json` và `so-demo-001.json` (bước 13 và 21). |
| Nhiều client cùng lúc thì sao? | Mỗi kết nối được phục vụ bởi một luồng riêng. Phiên đăng nhập gắn với từng kết nối, nên hai máy đăng nhập hai tài khoản không lẫn nhau. CSDL dùng `version_no` để phát hiện hai người sửa cùng một chứng từ (`VERSION_CONFLICT`, bước 49–50). |
| Client gửi gói sai hoặc mất kết nối giữa chừng? | Gói sai khuôn: server trả `PROTOCOL_ERROR` và đóng riêng kết nối đó. Lỗi ngoài dự kiến: server trả 500, ghi chi tiết, luồng phục vụ không sập. Các client khác vẫn chạy bình thường. |
| Bảo mật mật khẩu? | Mật khẩu lưu dạng băm bcrypt. Nhật ký gói tin ở client che mật khẩu và token. Server kiểm quyền theo vai trò: lệnh không đủ quyền trả 403 `FORBIDDEN`. |
| Vì sao nhân viên không thấy số lượng đặt hay số sổ sách? | Đếm mù: nhân viên phải đếm thật. Server không gửi các số đó cho vai trò nhân viên, nên chúng bị ẩn ngay từ dữ liệu chứ không chỉ trên giao diện. |
| Quy tắc nghiệp vụ được kiểm tra ở đâu? | Ở server. Ví dụ ở bước 17: `nv_nhan` tự đếm lại bị server chặn với mã 409, dù nút trên client vẫn bấm được. |
| Hệ thống có ghi lại lỗi, truy cập trái phép không? | Có. Mỗi lần đăng nhập thất bại ghi `LOGIN_FAILED` vào bảng `audit_logs` (giờ, tài khoản hoặc tên đã gõ, IP, lý do, lần sai thứ mấy); lần làm khóa ghi thêm `ACCOUNT_LOCKED`. Các dòng này commit trong giao dịch riêng nên còn lại dù gói trả lỗi. Admin xem ở *Dữ liệu nguồn → Nhật ký hệ thống* (lệnh `AUDIT_LIST`). Thêm vào đó, console server ghi mọi gói tin kèm mã kết quả. Xem bước 36. |
| Sai mật khẩu nhiều lần thì sao? | Sai liên tiếp 5 lần (cấu hình `MAX_FAILED_LOGIN_ATTEMPTS`) thì tài khoản bị khóa; gõ đúng cũng không vào được cho tới khi admin mở khóa. Đăng nhập đúng trước ngưỡng thì đếm về 0. Bước 32–38. |
| CSDL hoặc mạng gặp sự cố thì sao? | Server không sập. CSDL tắt: client nhận 503 `DB_UNAVAILABLE`, thao tác chưa được ghi; bật lại CSDL là chạy tiếp, không cần khởi động lại. Gói tin sai khuôn dạng: `PROTOCOL_ERROR`, đóng riêng kết nối đó. Client đứt mạng: client về màn *Kết nối*, server ghi ngắt đột ngột. Mọi sự cố hiện ở tab *Sự cố & CSDL* của màn hình theo dõi server và trong file `logs\server-<ngày giờ>.log`. |
| Admin xem được những gì? | Quản trị người dùng, danh mục, cấu hình, nhật ký hệ thống (`AD-1`) và xem Tổng quan (`QL-8.1`). Các quyền nghiệp vụ kho khác bị chặn ở server. |
| FEFO là gì? | First Expired, First Out: lô hết hạn sớm nhất xuất trước. Lô đã hết hạn không được cấp phát. |
| Kiểm thử thế nào? | 342 test (đơn vị, tích hợp, đầu cuối), chạy tự động trên GitHub Actions khi gộp mã. Trong đó có test giao thức, test đối chiếu kết quả của 9 vai trò, và test chạy kịch bản trên cửa sổ client thật. Danh sách ở Bảng 8.8 của báo cáo. |
| Dùng Tailscale (hoặc hotspot) có phải là dùng giao thức web không? | Không. Hotspot chỉ là mạng Wi-Fi chung. Tailscale là mạng riêng ảo ở tầng mạng: mỗi máy có thêm một card mạng với IP `100.x.y.z`. Ứng dụng vẫn mở socket TCP từ client tới cổng 9000 của server và gửi đúng khuôn gói tin của nhóm, không có HTTP hay API nào ở giữa. Đổi sang cùng Wi-Fi thì ứng dụng không phải sửa gì, chỉ đổi địa chỉ `--host`. |
| Phân công trong nhóm? | Theo README và chương 7 của báo cáo: Bình (lõi, socket server, client desktop, tích hợp), Phước (nhập kho, kiểm kê), Cường (xuất kho), Hiếu (nhiệm vụ, phê duyệt). |

---

## 5. Khi có sự cố trong buổi trình bày

| Sự cố | Xử lý nhanh |
|---|---|
| Máy B không kết nối được máy A qua hotspot | Kiểm tra hai máy cùng Wi-Fi của hotspot và IP lấy đúng card Wi-Fi. Đã cài Tailscale thì chuyển sang `--host 100.81.8.118 --cho 60 --cham 2`. |
| `tailscale status` ra `Logged out` | Đăng nhập lại: `& "C:\Program Files\Tailscale\tailscale.exe" up`. Nếu máy A bị **Remove** trên trang Machines thì phải chia sẻ lại cho máy B. |
| Vẫn không kết nối được | Chuyển sang **một máy**. Trên máy A, mở cửa sổ PowerShell thứ hai và chạy `.\.venv\Scripts\python.exe -m desktop.trinh_dien --cham 2`. Giải thích rằng client vẫn đi qua socket, tới `127.0.0.1:9000`. |
| Một bước báo lỗi đỏ trên bảng | Bấm **Bước tiếp** để chạy lại. Vẫn lỗi thì bấm **Bỏ qua bước** và làm bước đó bằng tay trên cửa sổ client. |
| Mạng chậm, báo "Chờ quá 30 giây" | Mở lại trình diễn với `--cho 60`. Dữ liệu đã làm vẫn còn, nên bỏ qua các bước đã xong. |
| Server bị tắt giữa chừng | Bật lại bằng `.\.venv\Scripts\python.exe -m server.socket_app --gui --log-file logs\server.log` (có `--gui` để mở lại màn hình theo dõi). **Không** chạy lại `chuan_bi_demo.ps1`, vì lệnh đó xóa dữ liệu. Trên client, bấm Kết nối lại. |
| Bước 44 báo không chạy được `docker` | Bước tắt/bật CSDL phải chạy trên máy A (máy có Docker và CSDL). Chạy trình diễn trên máy A (`--may A`) hoặc một máy; nếu CSDL đang tắt dở, chạy tay `docker start abest-wms-postgres` rồi bấm Bước tiếp. |
| Hết giờ | Tích **Tự chạy** cho các bước còn lại, vừa chạy vừa tóm tắt. |
