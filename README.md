# Master Router

Phần mềm CAM desktop thuần hình học: mở bản vẽ DXF/DWG, click chọn nét, gán kiểu gia công và xuất file G-code `.nc` đúng định dạng Mastercam/Mach3. Có xem trước toolpath và **mô phỏng cắt 3D (2.5D)** trực tiếp theo dữ liệu G-code. Không dùng AI/ML.

## Nhập thông số nhanh (chỉ 11 ô)

Panel trái chỉ hiện các giá trị **có trong G-code / comment đầu file**: `O0000(...)`, vật liệu, `T`, Ø dao, `S`, `Z lùi`, `Z tiếp cận`, tổng sâu, bước xuống, `F cắt`, `F đâm`. Các thông số hiếm (`stepover`, chiều dày phôi, bàn máy, dịch gốc, A0/CRLF/HOME, ramp/tab/cắt tinh, G2/G3...) nằm trong nút **“Tùy chọn nâng cao ▾”** (ẩn mặc định).

Quy trình 3 bước:
1. Chọn **vật liệu** (MDF/Gỗ/Nhôm/Acrylic) → các thông số ẩn tự lấy theo preset.
2. Nhập **Ø dao** và **tổng độ sâu**; nếu sửa tay ô nào, ô đó giữ giá trị của bạn khi đổi preset.
3. Bấm **“Dùng đề xuất”** nếu muốn quay lại toàn bộ giá trị preset.

Khi nhập sai (ví dụ `Z lùi <= Z tiếp cận`), dòng lỗi hiện ngay dưới card. `pytest -q` 45 test vẫn kiểm tra đủ `Params` đầy đủ qua `collect()`.

## Giao diện Light (Master Router)

- Header có logo **MR** (tạo bằng Pillow trong `scripts/make_logo.py`) + tên **Master Router**; toolbar nhóm rõ Tệp / Gia công / Xem, có nút **Giới thiệu** (tên, mô tả, tác giả Nguyễn Hải Đăng, SĐT 0908799042, email haidang34821@gmail.com) và nút trợ giúp; cửa sổ mô phỏng có thanh điều khiển icon riêng.
- Icon được **vẽ bằng Pillow** trong `ui/icons.py`, nét dày + nền tròn bo để hiển thị rõ trên nền sáng (không dùng emoji/font ngoài); palette Light & style `ttk` nằm trong `ui/theme.py`.
- Trang chính: **sidebar 2 tab** `Thông số` / `Gia công` xếp **1 cột** để nội dung nằm gọn trong chiều ngang sidebar (không bị che/cắt). Tab `Gia công` có các nút kiểu gia công xếp lưới `3×2`, checkbox **Hiện toolpath** và **Hiện giới hạn vùng làm việc**, nhóm **XOAY BẢN VẼ** (chọn `0°` / `90°` + Áp dụng). Bản vẽ **tự động căn tâm** vào khung làm việc `X[-200,0] Y[-250,0]` khi mở DXF và sau khi xoay; khung được vẽ bằng **nét đứt xanh** ngay trên canvas; mốc **HOME X-200 Y0 Z28** (theo dialog **Cài đặt**) được vẽ bằng **icon ngôi nhà đỏ** kèm nhãn lệch ngay góc trái-trên khung, nhãn khung dời sang góc phải-trên; **đường toolpath xem trước bắt đầu từ Home**, không còn từ `(0,0)`; góc dưới-trái canvas có overlay **X/Y theo vị trí chuột (mm)**. Phía dưới canvas **không còn thanh công cụ hay card/status** — canvas chiếm toàn bộ chiều cao bên phải. Trạng thái đã xoay/căn được lưu trong dự án `.mrc`. File `.mrc` lưu đầy đủ: nét bản vẽ, **các nét đang phay + kiểu gia công từng nét**, kiểu gia công đang chọn, góc xoay `0°/90°`, danh sách nét vẽ tay, trạng thái hiển thị toolpath/khung và toàn bộ thông số cắt; mở lại dự án khôi phục các giá trị này. Tab **Vẽ hình** có thể giữ chuột trái trên nét vừa tạo để kéo di chuyển **toàn bộ hình được nhấn** (kể cả khi hình đã bị tách thành nhiều cạnh); không kéo các hình khác dù đang được chọn, và click trong tab này **không gán toolpath**. Trong lúc kéo, canvas hiện **đồng thời**: (1) **khe hở tới nét lân cận** — nét khép kín lẫn nét hở (cạnh đã tách); hai hình **lồng nhau** đo **cả 4 hướng** trái/phải/trên/dưới bằng tia vuông góc từ trung điểm mỗi cạnh (bám **mặt thật**, đúng cả với cung tròn) — kể cả khi kéo **hình ngoài** (đo tới nét bên trong) hay kéo **hình trong** (đo tới nét bao ngoài); nét chỉ nằm một bên thì đo khoảng cách tối thiểu + hướng có tia giao; mỗi khoảng cách là đường đứt nối 2 mép + 2 vạch vuông góc chỉ báo mép + số mm, mỗi **(hướng, trong/ngoài)** giữ 1 nhãn gần nhất (đủ 2 nhãn/hướng khi có cả nét trong lẫn ngoài); (2) **4 khoảng cách tới khung làm việc** (nét chấm tím, luôn hiện). Chuyển sang tab **Gia công** để click chọn cạnh phay. Panel thông số có đơn vị mm, mm/ph, vòng/ph và tooltip giải thích từng ô.
- Đèn trạng thái trục chính: đỏ = dao dừng, xanh lá = dao đang quay; đồng hồ RPM tăng dần `0 → S...` khi khởi động.

## Yêu cầu

- Python 3.9+ (khuyến nghị 3.10/3.11/3.12).
- macOS, Windows 10/11, Linux (cần `python3-tk`: `sudo apt install python3-tk`).
- DWG cần [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) (miễn phí). Nếu chưa cài, hãy lưu bản vẽ sang DXF.

## Cài đặt & chạy

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py

# Windows (PowerShell)
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Dev dependencies (chỉ cần khi-test/build):

```bash
pip install pytest ruff pyinstaller
pytest -q
ruff check .
```

## Quy trình sử dụng

1. **Mở bản vẽ** (`Tệp → Mở bản vẽ DXF/DWG...`). Canvas hiển thị 1:1, có thanh công cụ zoom/pan.
2. Mở app mặc định chọn **Trên nét (ON)**. Chọn **kiểu gia công** ở panel trái (nếu cần OUT/IN/POCKET/DRILL), sau đó click vào từng cạnh/nét để chọn phay. Hình gộp (nhiều cạnh nối nhau) sẽ tự tách thành từng cạnh riêng khi click; chỉ cạnh được click được gán gia công. Click lại cạnh đang phay để **bỏ khỏi danh sách phay**, kể cả khi đã đổi kiểu gia công; click lần nữa sẽ gán kiểu mới. Kéo chuột trái để chọn khung; giữ `Shift` khi kéo để cộng thêm. Có thể **chọn cả layer** hoặc **Bỏ chọn tất cả**. OUT/IN/POCKET chỉ áp dụng cho nét kín; cạnh hở tự chuyển ON.
   - Tab **Vẽ hình**: dialog nhập kích thước có ô **Điểm đặt** cho hình vuông, chữ nhật, tam giác với 5 tuỳ chọn: `Tâm hình`, `Trái dưới`, `Trái trên`, `Phải trên`, `Phải dưới` — toạ độ X/Y nhập chính là vị trí điểm được chọn.
    - Nếu đã đo được **toạ độ thực tế của điểm bắt đầu trên phôi**, nhập `X thực tế / Y thực tế` trong card **ĐIỂM BẮT ĐẦU THỰC TẾ** (tab Gia công) rồi bấm **Set điểm bắt đầu**. App tìm điểm tương ứng gần nhất trên toolpath làm anchor, chọn nét đó làm nét đầu tiên; nếu điểm nằm giữa cạnh, toolpath được tách để bắt đầu đúng tại anchor. App tính offset `START - anchor` và **dịch toàn bộ bản vẽ/toolpath/NC** theo offset đó; `entity.points` gốc trong `.mrc` không bị ghi đè. Mô phỏng chạy từ HOME tới toạ độ START bạn nhập rồi bắt đầu phay. Nút **Lấy từ toolpath** điền điểm lập trình, **Bỏ offset** quay về điểm đầu mặc định.
   - Card **ĐIỂM BẮT ĐẦU THỰC TẾ** (tab Gia công): đo điểm đầu trên phôi, nhập `X/Y thực tế`, bấm **Set điểm bắt đầu**. App tự lấy điểm đầu của toolpath làm điểm lập trình, tính offset và **dịch toàn bộ bản vẽ/NC/mô phỏng** theo offset đó (không sửa `points` gốc trong `.mrc`). Mô phỏng chạy từ HOME tới đúng toạ độ bạn nhập rồi bắt đầu phay theo nét đã lập trình. Nút **Lấy từ toolpath** điền điểm lập trình, **Bỏ offset** đưa về toạ độ gốc. Trong tab **Gia công**, điểm đầu còn có marker **START** màu cam kéo trực tiếp trên canvas; kéo realtime cập nhật preview và NC (không sửa `points` gốc). Điểm đầu được lưu cùng thông số cắt trong `.mrc`.
4. **Định vị phôi theo điểm cố định (ốc eto)**: trong nút **Cài đặt** khai báo `X điểm G / Y điểm G` (toạ độ con ốc đo bằng dao trên máy), chọn **góc bbox vào G** (`BL`/`BR`/`TL`/`TR`), bật **Hiện dấu góc vuông** (mặc định ~10 px, nhãn nhỏ 7pt; đổi `Dấu px`, `Hít mm`). Dấu góc vuông màu cam luôn hiển thị trên canvas tại điểm G. Bấm **Kéo bản vẽ** trên thanh canvas rồi kéo **toàn bộ bản vẽ** cho góc bao tương ứng chạm vào G (có hít khi lệch ≤ ngưỡng + thước mm); hoặc bấm **Căn vào G** để khớp ngay, **Bỏ neo** để trở về gốc. Offset `Δ = G − góc_bbox` được áp **duy nhất** cho canvas, preview toolpath, file `.nc` và biên phôi mô phỏng; `entity.points` gốc trong `.mrc` không bị sửa. Khi bật định vị này thì offset **ĐIỂM BẮT ĐẦU THỰC TẾ** bị tắt để tránh cộng dồn. Cài đặt G lưu chung tại `~/.masterrouter/settings.json`, cờ dùng định vị và `Δ` lưu trong `.mrc`.
5. **Căn riêng một nhóm hình vào điểm G**: bấm nút **Chọn nhóm** trên thanh canvas (kéo khung sẽ chọn nhóm thay vì gán kiểu gia công), kéo khung bao quanh các hình cần định vị — mọi hình trong khung (kể cả hình đã gán kiểu) vào nhóm; giữ `Shift` kéo để **cộng thêm** vào nhóm đang có; click 1 hình để bật/tắt thành viên. Nhóm được vẽ bbox nét đứt cam + đường nối góc bbox → G kèm số mm (xanh **KHỚP G** khi đúng) **chỉ khi đang bật chế độ Chọn nhóm**; tắt chế độ (nút hoặc Esc) thì viền cùng màu tô cam biến mất còn vị trí đã căn vẫn giữ. Bấm **Căn nhóm vào G** ⇒ chỉ nhóm đó được dịch sao cho góc bbox chạm đúng G, **các hình khác giữ nguyên**, rồi **tự tắt chế độ Chọn nhóm và ẩn viền**; toolpath/NC/mô phỏng tính theo offset từng nhóm (`(GROUPS n ...)` trong header `.nc`). Khi **tách chọn cạnh (explode)** hay **xoá nét**, nhóm tự cập nhật id mới nên các cạnh tách vẫn giữ vị trí đã căn; mở DXF/xoay thì xoá nhóm cũ. Có thể tạo **nhiều nhóm**, mỗi nhóm một vị trí riêng; nhóm + offset lưu trong `.mrc` và khôi phục khi mở lại dự án. Nút **Bỏ chọn nhóm** xoá nhóm đang chọn và **hoàn lại vị trí** các hình về trước khi căn (nút tự vô hiệu khi chưa có nhóm).
6. Nhập thông số cắt (dao, chiều sâu, bước xuống, Z lùi/Z tiếp cận, tốc độ...).
   Panel **Vật liệu / Preset** có sẵn MDF, Gỗ thật, Nhôm, Acrylic và lưu preset mới vào `~/.masterrouter/material_presets.json`.
7. Bật **Hiện toolpath xem trước** để thấy đường cắt (đậm) và đường chạy nhanh G0 (nét đứt), kèm tổng chiều dài và thời gian ước tính.
8. **Xuất file .nc**: phần mềm hiện hộp thoại xác nhận đã dò Z=0 và chạy thử không phôi.
9. **Mô phỏng**: nút `Mô phỏng 3D` chạy theo G-code vừa xuất; `Mô phỏng file .nc...` nạp file G-code có sẵn. Mở cửa sổ mô phỏng ở chế độ **3D**, **tốc độ mặc định 1x** và **không tự chạy** — bấm `▶` để phát.
   - **Mô phỏng vận hành đầy đủ** theo code: chờ lệnh **tại HOME hiện tại** (mặc định `X-200 Y0 Z28`, đổi trong nút **Cài đặt**) → `M6` đổi dao → `M3` khởi động trục chính (dao quay) → tiếp cận/cắt → `M5` dừng quay → `G28` về HOME máy `(-200, 0, 28)` (theo cài đặt) → kết thúc. Nếu file không có `M3/M5`, mặc định quay trong lượt cắt và dừng ở cuối.
   - RPM lấy từ chữ `S` trong G-code (thiếu thì dùng thông số panel); **tốc độ quay hiển thị ~3 vòng/s** để nhìn rõ rãnh/lưỡi. Đèn báo: **đỏ = lưỡi dao dừng quay**, **xanh lá = lưỡi dao đang quay**, số bên dưới tăng dần `0 → S3500 vòng/ph` trong pha khởi động, giữ giá trị khi cắt và về `0` khi `M5`.
   - Dao hiển thị **đơn giản**: một đường ngắn dọc trục Z tại vị trí cắt + điểm đánh dấu (đỏ khi cắt, trắng khi chạy nhanh), đi theo **từng dòng code**. Nút bản đồ trên toolbar **bật/tắt toolpath + vệt phay**; mốc `HOME` tự ẩn khi bật camera bám dao.
   - Phôi là **mặt phẳng Z=0** tại đúng kích thước/hình dạng của nét DXF đã chọn (kể cả lỗ bên trong), không có viền quanh phôi. Dao chỉ đi theo dòng code và **tô một màu cam duy nhất** cho đoạn đã cắt (không có lớp trắng nền bên dưới, tránh hiểu lầm cắt hai lần); không tạo hốc/rãnh lõm. Khung nhìn/nền tối tự mở rộng để **phủ kín toàn bộ vùng dao đi qua** (biên DXF hợp nhất toolpath) cộng padding `max(8 mm, 8%)`; có **nền/đế xám nhạt** phía dưới như bàn máy, **không lưới/khung viền/số tick** — chỉ 3 đường trục màu kèm nhãn **X, Y, Z**.
   - Panel **CHƯƠNG TRÌNH G-CODE** bên phải chiếm **toàn chiều cao**, highlight dòng đang chạy bằng **nền xanh dương + chữ trắng** cho dễ đọc và tự cuộn; bấm vào dòng để nhảy tới.
   - Bảng điều khiển gọn: hàng `dòng trước | ▶/❚❚ | dòng kế | quay lại`, một thanh **tốc độ `1x–200x`** kèm nhãn số, đèn tín hiệu trục chính + số vòng/phút và khối thông tin tiến trình theo dòng code. **Đổi tốc độ khi đang phát không làm dừng mô phỏng**; ở tốc độ thấp mô phỏng vẫn tiến đều (luôn nhảy ít nhất một sample).
   - Panel hiển thị **Ø dao đang dùng** và thang đo 5 mm đặt sát góc phôi để đối chiếu kích thước mũi phay với thông số đã nhập.
    - **Chuyển 2D/3D**: nút chế độ trên thanh công cụ đổi giữa mô phỏng 3D và **mô phỏng 2D nhìn thẳng từ trên xuống (trục XY thật)** với nền chữ nhật **xám nhạt phủ kín toàn bộ vùng làm việc `X[-200,0] Y[-250,0]` và vùng dao đi qua**, điểm cần phay nằm giữa khung; khi ở 2D, các nút góc nhìn/bám dao bị vô hiệu hoá, phôi và vệt cắt vẫn hiển thị đúng, vị trí phát được giữ nguyên.
    - **Zoom**: cả 2 chế độ 2D/3D đều có nút **Phóng to / Thu nhỏ / Vừa khung** và cuộn chuột để zoom; zoom 3D giữ góc nhìn, không bị đặt lại khi phát (cho đến khi bấm Vừa khung hoặc đổi góc nhìn/chế độ).
   - Camera 3D có **góc chuẩn**, **nhìn từ trên xuống** và **bám theo mũi dao**, đồng thời vẫn cho phép kéo chuột để xoay tự do.

### Màu nét trên canvas

| Kiểu | Màu |
|---|---|
| Chưa chọn | xám |
| OUT – cắt ngoài | đỏ |
| IN – cắt trong | xanh dương |
| ON – trên nét | xanh lá |
| POCKET – khoét lòng | cam |
| DRILL – khoan | tím |

## Kiểu gia công

- **OUT**: offset ra ngoài `dao/2`, chỉ áp dụng nét kín, mặc định CCW (climb).
- **IN**: offset vào trong `dao/2`; lỗ nhỏ hơn dao → cảnh báo và bỏ qua; mặc định CW.
- **ON (Trên nét)**: chạy đúng tâm nét, áp dụng được cho nét hở.
- **CUT (Phay theo nét)**: hạ dao **một lần đúng tổng chiều sâu**, cắt liên tục theo từng đoạn của nét, **không nhấc dao giữa các đoạn**; vẫn nhấc khi kết thúc nét/chuyển sang nét khác. Dùng khi bạn muốn phay/cắt theo nét có sẵn mà không chia lượt `step_down`.
- **POCKET**: lặp offset vào trong theo `stepover`, mặc định từ trong ra ngoài.
- **DRILL**: khoan tâm hình tròn/đường kín. Mặc định khoan **1 lần** xuống đúng `total_depth` (không chia lượt); bật **“Khoan peck nhiều lượt (theo bước xuống)”** trong Tùy chọn nâng cao để chia nhiều lượt theo `step_down`, mỗi lượt nhấc lên `clear_z`.

Nét hở khi chọn OUT/IN/POCKET bị cảnh báo và tự chuyển thành ON.

Chia lượt Z theo chiều dương: `step_down, 2*step_down, ..., total_depth` (lượt cuối đúng chiều sâu). Thứ tự các nét dùng **nearest-neighbor toàn cục**: từ Home đang cài đặt (hoặc điểm đầu thực tế đã Set), luôn chọn nét chưa cắt gần dao nhất; contour kín được xoay và nét hở được đảo để bắt đầu từ đầu gần nhất. Các pass cùng `group_id` trong một hình được cắt liên tiếp: **không nhấc Z** dù các cạnh nằm xa nhau trong cùng hình, chỉ `G0 Zsafe` khi sang hình/group khác. Đầu chương trình dùng `G43 H..` **không kèm Z**; dao giữ Z khi đi từ HOME tới điểm G54 và chỉ hạ Z tại điểm cắt. Tab **Gia công** có card **VÀO / RA DAO** (mặc định **tắt**, tự bật khi cần) với chiều dài mm: lead chạy ở **Z cắt** và cắt luôn phần ngoài phôi, nên không làm đổi kích thước chi tiết nhưng tổng đường cắt tăng thêm lead-in + lead-out. Ví dụ line 7 mm + lead 3/3: dao cắt `-3..10` (13 mm), phần `-3..0` và `7..10` nằm ngoài phôi. Chỉ áp đầu/cuối chuỗi nét hở cùng hình và chỉ ở lượt Z cuối. Các tùy chọn nâng cao: ramp, tab giữ chi tiết, cắt thô + cắt tinh, xuất G2/G3 (I,J tương đối) thay vì nói đoạn thẳng.

## Định dạng G-code

Post-processor `core/posts/mach3.py` sinh file theo mẫu máy đã chạy ổn (`samples/KHUON_ROUTER_ATM_1301_kep.NC`):

- CRLF, bắt đầu/kết thúc bằng `%`, `O0000(TEN CHUONG TRINH)`.
- Xuất modal; số theo kiểu Mastercam (`.5`, `-1.2`, `10`, `0.`, `F400.`).
- Hai độ cao riêng: `safe_z` (lùi dao giữa nét) và `clear_z` (tiếp cận nhanh).
- Dùng `G0 G1 G2 G3 G17 G21 G28 G40 G43 G49 G54 G80 G90 G91 M3 M5 M6 M30`, `T H S F A`. Không dùng `G41/G42`.
- Kết thúc `M5 → G91 G28 Z0. → G90 → G28 X-200. Y0. A0. → M30` (X/Y HOME lấy theo dialog **Cài đặt**, lưu tại `~/.masterrouter/settings.json`).

## An toàn (bắt buộc đọc)

- **Z=0 luôn là mặt trên phôi** (có comment trong đầu file `.nc`).
- Luôn dò Z lại trên máy và chạy thử không phôi trước khi cắt thật.
- Không cho xuất nếu: `tool_dia`, `total_depth`, `step_down`, `feed`, `plunge_feed` ≤ 0; `step_down > total_depth`; `safe_z <= clear_z`.
- Cảnh báo nếu tổng chiều sâu vượt chiều dày phôi quá 1 mm hoặc `step_down > tool_dia`.
- Mô phỏng chỉ để kiểm tra trực quan; không thay thế chạy thử.

## Cấu trúc

```
main.py                     entry point
core/                       toàn bộ logic, KHÔNG import Tkinter/matplotlib
  models.py                 Entity / Operation / Params / Project
  dxf_loader.py             DXF/DWG → polyline, làm phẳng 0.02mm, nối 0.01mm
  geometry.py               polygon, offset, hướng, nối nét
  toolpath.py               OUT/IN/ON/POCKET/DRILL, lượt Z, sắp xếp
  gcode.py                  điều phối sinh chương trình + thống kê
  gcode_parser.py           parse .nc → move (G0/G1/G2/G3)
  simulation.py             timeline G0/G1/G2/G3 + mô phỏng height-field 2.5D
  posts/mach3.py            post-processor Mach3
  presets.py / project_io.py
ui/                         Tkinter + matplotlib
tests/                      pytest
samples/                    bản vẽ mẫu + file .nc tương ứng
scripts/make_samples.py     tạo lại file mẫu
```

## Test

```bash
pytest -q     # 153 tests, gồm golden file, timeline mô phỏng, renderer 3D và round-trip parse .nc
ruff check .
```

Test golden so sánh **từng dòng** thân chương trình (từ `T2 M6` đến `%`) với file mẫu 45 đường cắt. File gốc `KHUON_ROUTER_ATM_1301_kep.NC` của máy không được cung cấp cùng đặc tả; `samples/` chứa bản **dựng lại** từ 45 contour theo đúng định dạng tham chiếu để làm regression fixture. Thay nó bằng file thật của máy nếu có để kiểm chứng chéo.

## Đóng gói .exe / app

```bash
# Windows: tạo masterrouter.exe trong dist/
pyinstaller --noconfirm --clean dxf2nc.spec

# macOS: tạo dist/masterrouter.app
pyinstaller --noconfirm --clean dxf2nc.spec
```

`dxf2nc.spec` (tên build `masterrouter`) dùng `--onedir` (dễ debug, chạy trên máy sạch không cần Python). Trên Linux chạy trực tiếp `python main.py` hoặc build bằng PyInstaller tương tự.

## Giả định

- **Gốc/toạ độ**: file Mastercam tham chiếu `tests/data/mastercam_reference.nc` có bbox `X -114.76..0, Y -115.409..0, Z -1.2..10`. Nút **“Căn tâm theo file NC mẫu…”** trong tab Nâng cao tự đặt `translate_x/y` để đưa **tâm XY** của toolpath về đúng tâm file mẫu (không scale, không đổi kích thước). Dùng khi G-code xuất ra bị lệch gốc so với chương trình Mastercam gốc.
- **Điểm cố định (ốc eto)**: mốc định vị là một điểm vật lý cố định trên phôi, đo bằng dao trên máy; bản vẽ không chứa điểm này. App chỉ giải **tịnh tiến XY** (`Δ = G − góc_bbox`), giả định phôi đã kẹp đúng hướng (0°/90°). Nếu điểm cố định nằm trong vùng bị cắt, không dùng làm mốc. Khi bật định vị theo G, app tự tắt offset điểm đầu để không cộng dồn hai phép dịch.
- Soft limits khi **xuất `.nc`** chỉ kiểm tra **X/Y** theo khung làm việc `X[-200, 0]`, `Y[-250, 0]` (bỏ qua Z, vì `Z lùi dao`/`safe_z` không phải vùng cắt). Khi toolpath vượt X/Y, app hiện **cảnh báo nhưng vẫn cho xuất** `.nc`. Khung làm việc/mô phỏng vẫn dùng `WORK_LIMITS` đầy đủ `X[-200,0] Y[-250,0] Z[-28,0]`. Cửa sổ mô phỏng vẽ thêm **khung làm việc nét đứt xanh** và mở rộng khung nhìn để luôn thấy vùng `X[-200,0] Y[-250,0]`; nút **Khung** trên thanh công cụ bật/tắt khung này.
- Đơn vị mm, G21; **Z dương là cắt sâu vào phôi**: `Z0` mặt phôi đã dò, `Z0.5` tiếp cận, `G1 Z1.2` cắt sâu 1.2 mm. `Z lùi dao` vẫn là độ cao an toàn lớn hơn Z tiếp cận.
- HOME máy mặc định là `(-200, 0, 28)`; đổi trong nút **Cài đặt** trên toolbar → lưu `~/.masterrouter/settings.json`, áp dụng ngay cho xuất `.nc`, canvas và mô phỏng 2D/3D. Mô phỏng luôn bắt đầu tại HOME này. Bỏ qua điểm trung gian của `G28`. Đoạn về HOME **không vẽ lên mặt phôi** (chỉ hiển thị mốc HOME/info) để toolpath không bị kéo ra ngoài vật liệu.
- Phôi mô phỏng **theo đúng biên dạng DXF** khi mô phỏng từ dự án đang mở (các nét khép kín tạo thành biên ngoài + lỗ). Khi mô phỏng file `.nc` độc lập, không có DXF nguồn nên dùng các contour cắt khép kín làm biên. Phôi là **mặt phẳng phẳng Z=0**, không mô phỏng độ sâu/hốc. Với `OUT`, dao có thể vượt nhẹ biên theo thiết kế; đây là offset hợp lệ, không phải lỗi hiển thị.
- Thời gian đổi dao/khởi động trục là ước lượng (~1 s và ~0.8 s) chỉ để mô phỏng, không ảnh hưởng G-code xuất ra.
- Mô phỏng 2.5D: dao phẳng (flat end mill) dạng trụ, vẽ chi tiết gồm chuôi, thân có rãnh xoắn và mặt đáy 4 lưỡi; dao luôn nổi trên mặt phôi để dễ thấy điểm cắt. Bỏ qua gia tốc/gia tốc trục chính, undercut và dao cầu.
- Cắt climb mặc định: OUT ngược chiều kim đồng hồ, IN thuận chiều; đổi được trong tab **Nâng cao**.
- Offset dùng `shapely` kiểu mitre (góc nhọn).
- Khi dữ liệu mơ hồ, ưu tiên nâng dao cao và cắt nông.
- Lỗi không làm crash app: hộp thoại tiếng Việt + log tại `masterrouter.log`.
