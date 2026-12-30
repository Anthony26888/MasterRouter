# AGENT_SPEC: Phần mềm CAM tạo G-code (.nc) cho Mach3 từ bản vẽ DXF/DWG

> File này là **đặc tả yêu cầu** để giao cho AI agent (Claude Code, Cursor, Copilot Agent...) xây dựng phần mềm.
> Cách dùng: đặt file này ở thư mục gốc dự án rồi ra lệnh: *"Đọc AGENT_SPEC.md và thực hiện theo từng Milestone, hoàn thành và test xong milestone này mới sang milestone sau."*

---

## 1. Mục tiêu

Xây dựng phần mềm desktop cho phép:

1. Mở bản vẽ **DXF** (và **DWG** qua ODA File Converter).
2. Hiển thị bản vẽ 2D, người dùng **click chọn từng nét vẽ** để gia công.
3. Gán **kiểu gia công** cho mỗi nét và **tự nhập thông số** cắt.
4. Xuất file G-code **`.nc`** mà **Mach3** đọc và chạy được.

**Không dùng AI/ML trong sản phẩm.** Đây là bài toán CAM hình học thuần túy.

## 2. Công nghệ

| Hạng mục | Lựa chọn |
|---|---|
| Ngôn ngữ | Python 3.9+ |
| Đọc DXF/DWG | `ezdxf` (DWG qua `ezdxf.addons.odafc` + ODA File Converter) |
| Offset / bù dao | `shapely` (hoặc `pyclipper`) |
| Giao diện | Tkinter + `matplotlib` (giai đoạn đầu); có thể nâng lên PyQt6 |
| Test | `pytest` |
| Đóng gói | `pyinstaller` ra file `.exe` cho Windows |

Chỉ dùng thư viện mã nguồn mở, ghi rõ trong `requirements.txt`.

## 3. Cấu trúc thư mục yêu cầu

```
dxf2nc/
├── AGENT_SPEC.md
├── README.md
├── requirements.txt
├── main.py                  # điểm khởi động
├── core/
│   ├── dxf_loader.py        # đọc DXF/DWG -> list Entity
│   ├── geometry.py          # chuyển entity thành polyline, kiểm tra kín, hướng
│   ├── toolpath.py          # offset, pocket, drill, ramp, tab, sắp xếp thứ tự
│   ├── gcode.py             # sinh G-code theo post-processor
│   ├── posts/
│   │   └── mach3.py         # định dạng riêng cho Mach3
│   └── models.py            # dataclass: Entity, Operation, Params
├── ui/
│   ├── main_window.py
│   ├── canvas.py            # vẽ, zoom, pan, chọn nét
│   └── params_panel.py
├── tests/
│   ├── data/                # file DXF mẫu
│   └── test_*.py
└── samples/
```

**Quy tắc:** phần `core/` **không được import** Tkinter/Qt/matplotlib, để test được không cần giao diện.

## 4. Mô hình dữ liệu

```python
@dataclass
class Entity:
    id: int
    layer: str
    points: list[tuple[float, float]]   # polyline đã làm phẳng
    closed: bool
    source_type: str                    # LINE, ARC, CIRCLE, ...
    # nếu là ARC/CIRCLE: lưu thêm tâm, bán kính, góc để xuất G2/G3

@dataclass
class Operation:
    entity_id: int
    kind: Literal["OUT", "IN", "ON", "POCKET", "DRILL"]
    depth: float | None = None          # None = dùng giá trị chung
    feed: float | None = None
    tabs: bool = False

@dataclass
class Params:
    tool_dia: float
    total_depth: float
    step_down: float
    safe_z: float
    feed: float
    plunge_feed: float
    spindle_rpm: int
    stepover: float
    # mở rộng: ramp_angle, tab_width, tab_height, tab_count, ...
```

## 5. Yêu cầu chức năng

### 5.1 Đọc bản vẽ
- Hỗ trợ: `LINE`, `ARC`, `CIRCLE`, `LWPOLYLINE`, `POLYLINE`, `SPLINE`, `ELLIPSE`.
- Làm phẳng đường cong với sai số tối đa **0.02 mm** (cấu hình được).
- Nối các nét rời có đầu mút trùng nhau (dung sai 0.01 mm) thành đường liền.
- Mở `.dwg`: gọi ODA File Converter; nếu chưa cài thì báo lỗi rõ ràng, hướng dẫn lưu sang DXF.
- Báo cảnh báo (không crash) khi gặp entity không hỗ trợ (TEXT, HATCH, BLOCK...).

### 5.2 Giao diện và chọn nét
- Canvas hiển thị bản vẽ, tỷ lệ 1:1 (`aspect equal`), có **zoom, pan**.
- **Click** một nét để chọn/bỏ chọn. Màu theo kiểu gia công:
  Cắt ngoài đỏ, Cắt trong xanh dương, Trên nét xanh lá, Khoét lòng cam, Khoan tím, chưa chọn xám.
- **Kéo khung** để chọn nhiều nét; giữ Shift để thêm vào vùng chọn.
- Chọn theo **layer**; nút **bỏ chọn tất cả**.
- Hiển thị kích thước bao của bản vẽ và số nét đã chọn.
- Panel **thông số** nhập tay, kiểm tra hợp lệ (số, > 0), báo lỗi dễ hiểu.
- Lưu và nạp **bộ thông số theo vật liệu** (JSON): MDF, gỗ thật, nhôm, acrylic.
- Lưu và mở **dự án** (`.json`) gồm đường dẫn bản vẽ, các nét đã chọn, kiểu gia công, thông số.
- Kéo hình vẽ tay (tab **Vẽ hình**): hiện **đồng thời** (1) **khe hở tới nét lân cận** — nét khép kín (`entity_polygon`) lẫn nét hở (`entity_lines`); hai hình **lồng nhau** (kéo hình trong `other.contains(moving)` hoặc kéo hình ngoài `moving.contains(other)`) ⇒ `directional_gaps()` phóng tia vuông góc từ **trung điểm 4 cạnh** (trái/phải/trên/dưới) tới biên nét kia ⇒ thấy đủ 4 khoảng cách (ví dụ vuông 40×40 trong vuông 100×100 ⇒ 30 mm × 4, kéo hình nào cũng vậy); nét chỉ nằm một bên ⇒ khoảng cách tối thiểu (`nearest_points` với `boundary`) + hướng có tia giao; mỗi khoảng cách vẽ đường đứt + 2 vạch mép + số mm, mỗi **(hướng, trong/ngoài)** giữ 1 nhãn gần nhất (đủ 2 nhãn/hướng); (2) **4 khoảng cách tới khung làm việc** (`frame_gaps()`, nét chấm tím) — luôn hiện.

### 5.3 Kiểu gia công

| Kiểu | Quy tắc |
|---|---|
| `OUT` Cắt ngoài | Offset ra ngoài `tool_dia/2`. Chỉ áp dụng nét kín. |
| `IN` Cắt trong | Offset vào trong `tool_dia/2`. Nếu offset rỗng (lỗ nhỏ hơn dao) → cảnh báo, bỏ qua. |
| `ON` Trên nét | Chạy đúng tâm nét, áp dụng cả nét hở. |
| `POCKET` Khoét lòng | Offset vào trong lặp lại theo `stepover` cho đến khi rỗng. Cắt từ trong ra ngoài hoặc ngoài vào (cấu hình). |
| `DRILL` Khoan | Tại tâm của hình tròn/kín; mặc định khoan **1 lần** xuống `total_depth`; bật `drill_peck` (Tùy chọn nâng cao) để chia nhiều lượt (peck) theo `step_down`. |

Nét hở được chọn `OUT/IN/POCKET` thì **cảnh báo** và tự chuyển thành `ON`.

### 5.3b Định vị phôi theo điểm cố định (ốc eto)
- Trong **Cài đặt** khai báo điểm cố định `anchor_x/anchor_y` (toạ độ máy đo bằng dao), góc bbox cần khớp `anchor_corner` (`BL/BR/TL/TR`), bật/tắt dấu góc vuông, ngưỡng hít `anchor_snap_tol` (mm) và kích thước dấu `anchor_size_px` (px cố định trên canvas, mặc định 10 px, nhãn 7pt). Lưu tại `~/.masterrouter/settings.json`.
- Canvas vẽ dấu góc vuông tại điểm G; chế độ **Kéo bản vẽ** kéo toàn bộ bản vẽ (chỉ đổi `display_offset`, không sửa `entity.points`), hít góc bbox vào G khi lệch ≤ ngưỡng, hiện thước mm; nút **Căn vào G** / **Bỏ neo**.
- Offset `Δ = G − góc_bbox` là nguồn dịch duy nhất cho canvas, preview, `.nc` (cờ `Params.use_anchor`) và biên phôi mô phỏng; bật định vị G thì tắt offset điểm đầu để không cộng dồn. Header `.nc` ghi `(ANCHOR G X.. Y.. CORNER .. OFFSET X.. Y..)`.
- Cảnh báo nếu G nằm ngoài khung làm việc hoặc góc bbox chưa khớp G.
- **Nhóm hình**: bật chế độ **Chọn nhóm** ⇒ kéo khung tạo nhóm (mọi hình trong khung, kể cả đã gán kiểu); `Shift`+kéo cộng thêm; click 1 hình bật/tắt thành viên. **Viền vàng/tô cam chỉ vẽ khi `group_mode` bật** (`_draw_groups`, `refresh_colors`). Mỗi nhóm có offset riêng; **Căn nhóm vào G** dịch đúng nhóm đó (`Δ = G − góc_bbox nhóm`), các hình khác giữ nguyên, rồi **tự tắt chế độ Chọn nhóm + ẩn viền** (giữ offset). Toolpath dịch theo offset từng entity (`apply_entity_offsets`), header `.nc` ghi `(GROUPS n ...)`, nhóm lưu trong `.mrc` (`Project.groups`). **Explode** khi chọn cạnh / **xoá nét** cập nhật id trong nhóm (`replace_group_entity`, `remove_group_entities`) ⇒ cạnh tách giữ vị trí đã căn; mở DXF/xoay xoá nhóm. Nút **Bỏ chọn nhóm** xoá nhóm đang chọn và hoàn vị trí (xoá `Group` ⇒ offset theo nhóm mất, hình về vị trí gốc).

### 5.4 Sinh toolpath
- Chia nhiều lượt theo Z: `-step_down, -2*step_down, ... , -total_depth` (lượt cuối đúng bằng độ sâu).
- Đường kín: sau lượt đầu giữ dao dưới, hạ tiếp Z tại điểm đầu. Đường hở: nâng dao về `safe_z` mỗi lượt.
- **Thứ tự cắt tối ưu:** lỗ/biên trong trước, biên ngoài sau cùng; trong cùng nhóm chọn nét gần nhất tiếp theo (nearest neighbor) để giảm quãng chạy không.
- Hướng cắt: mặc định **climb milling** (cắt ngoài ngược chiều kim đồng hồ, cắt trong thuận chiều), có tùy chọn đổi.
- Ramp xuống dần (tùy chọn) thay vì đâm thẳng Z.
- **Tab giữ chi tiết** (tùy chọn) khi cắt ngoài: số tab, rộng, cao.
- Cắt thô + cắt tinh (tùy chọn): chừa 0.2 mm lượt đầu, lượt tinh chạy sát biên.

### 5.4b Xuất cung tròn
Giai đoạn nâng cao: nếu nét gốc là ARC/CIRCLE và offset vẫn là cung, xuất **G2/G3** (dùng I, J tương đối) thay cho đoạn thẳng nhỏ. Mặc định vẫn cho phép chọn "chỉ G1".

### 5.5 Xuất G-code cho Mach3 (theo file máy chạy tốt)

**File chuẩn tham chiếu:** `samples/KHUON_ROUTER_ATM_1301_kep.NC` (Mastercam → Mach3, máy đã chạy ổn). Post-processor `core/posts/mach3.py` phải sinh ra định dạng **giống hệt** file này.

Cấu trúc bắt buộc:

```
%
O0000(TEN CHUONG TRINH)
(DATE=DD-MM-YY - dd-mm-yy TIME=HH:MM - hh:mm)
(MATERIAL - ...)                      ; tùy chọn
( T2 | FLAT END MILL - 5 | H2 )
G21
G0 G17 G40 G49 G80 G90
T2 M6                                 ; tùy chọn bật/tắt
G0 G90 G54 X.. Y.. A0. S3500 M3       ; A0. tùy chọn
G43 H2 Z10                            ; đi cùng T..M6
Z.5                                   ; tiếp cận nhanh sát phôi
G1 Z-1.2 F400.                        ; đâm xuống
X-25.245 F500.                        ; cắt
G0 Z10                                ; nâng dao giữa các nét
...
M5
G91 G28 Z0.
G28 X0. Y0. A0.
M30
%
```

Quy tắc định dạng:
- Xuống dòng **CRLF**; mở đầu và kết thúc bằng dòng `%`; chương trình bắt đầu `O0000(...)`.
- Xuất **modal**: chỉ in `G`, `X`, `Y`, `Z`, `F` khi giá trị thay đổi so với dòng trước.
- Định dạng số kiểu Mastercam: tối đa 3 số lẻ, bỏ số 0 thừa (`.5`, `-1.2`, `10`, `0.`); tốc độ `F` luôn có dấu chấm (`F400.`).
- Hai độ cao riêng: **Z lùi dao** giữa các nét (mặc định 10) và **Z tiếp cận nhanh** (mặc định 0.5); đâm xuống bằng `G1` với tốc độ đâm.
- Thứ tự mỗi nét: `G0 Z lùi` → `G0 X Y` → `G0 Z tiếp cận` → `G1 Z sâu F đâm` → `G1 ... F cắt`.
- Kết thúc về HOME bằng `G91 G28 Z0.` rồi `G28 X0. Y0.` (tùy chọn); không dùng `G0 X0 Y0` theo gốc phôi.
- Lệnh cho phép: `G0 G1 G2 G3 G17 G21 G28 G40 G43 G49 G54 G80 G90 G91 M3 M5 M6 M30`, các từ `T H S F A`. Không dùng `G41/G42`.
- Đuôi file mặc định `.NC` (cho phép `.tap`, `.txt`).
- Tên chương trình, vật liệu, số dao, trục A đều nhập được từ giao diện.

**Bài test hồi quy bắt buộc (golden file):** dựng lại bản vẽ DXF từ 45 đường cắt của file mẫu, chạy phần mềm với thông số (dao 5, sâu 1.2, F500, đâm F400, S3500, lùi 10, tiếp cận 0.5) thì phần thân chương trình từ dòng `T2 M6` đến `%` phải **trùng khớp 100% từng dòng** với file mẫu.

### 5.6 Xem trước và mô phỏng
- Hiển thị **đường chạy dao** (toolpath) chồng lên bản vẽ: đường cắt màu đậm, đường chạy nhanh G0 nét đứt.
- Hiển thị tổng chiều dài đường cắt và **thời gian gia công ước tính**.
- Cảnh báo nếu toolpath vượt vùng hành trình máy (nhập kích thước bàn máy X, Y).

## 6. Yêu cầu phi chức năng

- Chạy trên **Windows 10/11**, Python 3.9+; không cần quyền admin.
- File DXF 10.000 nét vẫn mở và thao tác mượt (chọn nét < 200 ms).
- Giao diện **tiếng Việt**; mã nguồn và tên biến tiếng Anh; comment tiếng Việt hoặc Anh đều được.
- Không crash khi dữ liệu xấu: mọi lỗi đưa lên hộp thoại dễ hiểu, ghi log ra `dxf2nc.log`.
- Mọi hàm trong `core/` có type hints và docstring ngắn.
- Mã tuân thủ PEP8, chạy qua `ruff` hoặc `flake8` không lỗi.

## 7. Lộ trình (làm tuần tự, mỗi milestone phải test xong)

| # | Milestone | Tiêu chí hoàn thành |
|---|---|---|
| M1 | `core`: đọc DXF, làm phẳng, nối nét | Test trên 5 file DXF mẫu, số nét và tọa độ đúng |
| M2 | `core`: toolpath OUT/IN/ON + chia lượt Z | Test hình chữ nhật, tròn, chữ L; so sánh với kết quả tính tay |
| M3 | `core`: POCKET, DRILL, sắp xếp thứ tự | Pocket phủ kín vùng, không lẹm ra ngoài biên |
| M4 | `core`: sinh G-code Mach3 | File `.nc` đúng cú pháp; nạp được vào Mach3 hoặc trình mô phỏng NC Viewer |
| M5 | UI: mở file, hiển thị, click chọn, panel thông số, xuất `.nc` | Quy trình đầy đủ chạy được bằng tay |
| M6 | UI: kéo khung chọn, zoom/pan, preview toolpath, lưu dự án, preset vật liệu | |
| M7 | Nâng cao: DWG, G2/G3, tab, ramp, cắt tinh | |
| M8 | Đóng gói `.exe`, viết `README.md` có ảnh hướng dẫn | Chạy được trên máy sạch không cài Python |

**Quy tắc làm việc cho agent:**
1. Hoàn thành milestone hiện tại, chạy `pytest`, báo kết quả, rồi mới sang milestone tiếp.
2. Không đổi cấu trúc thư mục hoặc thư viện đã chốt nếu chưa hỏi.
3. Khi gặp điểm mơ hồ, chọn phương án an toàn nhất cho máy (ưu tiên nâng dao cao, cắt nông) và ghi vào `README.md` mục "Giả định".
4. Không thêm tính năng ngoài danh sách này.

## 8. Test bắt buộc

| Test | Kỳ vọng |
|---|---|
| Hình chữ nhật 100×60, dao 6, `OUT` | Toolpath là hình chữ nhật 106×66, góc nhọn (join mitre) |
| Hình tròn Ø20, dao 6, `IN` | Đường tròn bán kính 7 |
| Hình tròn Ø5, dao 6, `IN` | Cảnh báo "lỗ nhỏ hơn dao", không xuất đường chạy |
| `total_depth=18.5`, `step_down=3` | 7 lượt: -3, -6, -9, -12, -15, -18, -18.5 |
| Nét hở chọn `OUT` | Cảnh báo và chuyển thành `ON` |
| Pocket hình chữ nhật 50×30, dao 6, stepover 2.5 | Các vòng offset không vượt biên, đóng kín |
| File `.nc` | Mọi dòng thuộc tập lệnh cho phép (mục 5.5); không có `nan`, `inf`, ký hiệu `e` |
| Golden file | Thân chương trình trùng 100% `KHUON_ROUTER_ATM_1301_kep.NC` (mục 5.5) |
| Tọa độ DXF âm hoặc lệch xa gốc | Vẫn đúng; tùy chọn dịch gốc hoạt động |
| Round trip | Xuất `.nc` rồi parse lại, bounding box khớp bản vẽ cộng/trừ bù dao |

## 9. An toàn (bắt buộc đưa vào phần mềm)

- Z=0 luôn là **mặt trên phôi**; ghi rõ trên giao diện và trong phần đầu file `.nc` (comment).
- Trước khi xuất, hiện hộp thoại nhắc: *"Đã dò Z=0 ở mặt phôi chưa? Đã chạy thử không phôi chưa?"*
- `safe_z` phải > 0; `total_depth` > 0; `step_down` ≤ `total_depth`; `feed` và `plunge_feed` > 0. Vi phạm thì **không cho xuất**.
- Cảnh báo nếu `total_depth` lớn hơn chiều dày phôi đã nhập quá 1 mm (nguy cơ cắt vào bàn máy).
- Cảnh báo khi `step_down` lớn hơn đường kính dao.

## 10. Đầu ra cuối cùng cần bàn giao

1. Mã nguồn đúng cấu trúc mục 3.
2. `requirements.txt`, `README.md` (cài đặt, hướng dẫn, ảnh chụp màn hình, mục "Giả định").
3. Bộ test `pytest` chạy xanh.
4. File `.exe` đóng gói bằng PyInstaller.
5. 3 bản vẽ mẫu trong `samples/` kèm file `.nc` đầu ra tương ứng.

## 11. Mã nguồn tham khảo

Nếu đã có sẵn bản mẫu `dxf2nc.py` (một file duy nhất, đã chạy được: đọc DXF, click chọn nét, 5 kiểu gia công, xuất `.nc`), agent hãy **dùng làm tham chiếu logic** rồi **tách thành cấu trúc ở mục 3** và mở rộng theo các milestone, không viết lại từ đầu.

---

## Câu lệnh khởi động gợi ý cho agent

```
Đọc kỹ AGENT_SPEC.md ở thư mục gốc. Bắt đầu từ Milestone M1.
Tạo cấu trúc thư mục, requirements.txt, rồi cài đặt core/dxf_loader.py cùng test.
Sau khi pytest xanh, tóm tắt kết quả và hỏi tôi trước khi sang M2.
```
