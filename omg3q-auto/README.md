# OMG3Q – tự động vượt ải (普通副本) trên BlueStacks

Tool chụp màn hình BlueStacks qua ADB, nhận diện nút bằng ảnh mẫu (OpenCV) rồi bấm.
Không sửa game, không đụng vào dữ liệu.

## Chuẩn bị (một lần)
1. BlueStacks: Settings → Advanced → bật **Android Debug Bridge (ADB)**.
2. Độ phân giải BlueStacks nên để **1600x900** (ảnh mẫu được cắt ở cỡ này).
3. Python đã có `opencv-python` và `numpy` (`pip install opencv-python numpy`).
4. Trong trận nên bật sẵn **自动** (tự đánh) và **x3**.

## Chạy
Mở game ở màn **普通副本** (bản đồ chương hoặc bản đồ thế giới), rồi:

```powershell
python omg3q_auto.py              # chạy đến khi thua / kẹt / Ctrl+C
python omg3q_auto.py --max 30     # dừng sau 30 trận thắng
```
Hoặc nháy đúp `run.bat`.

## Vòng lặp
1. Ở bản đồ chương: nhận **rương sao** (10/20/30) và **rương trên đường đi** nếu nút 领取 màu cam
   (nút xám = chưa đủ điều kiện → đóng, thử lại sau vài trận).
2. Tìm biểu tượng **2 thanh kiếm** (ải/chương tiếp theo) → bấm bên dưới.
3. Bảng thông tin ải → bấm **挑战**. Nếu hiện bảng **提示** (战力碾压) → chọn **挑战** (đánh bình thường).
4. Hội thoại → bấm **跳过剧情**. Bảng thông báo → bấm dòng **点击任意空白区域关闭**. Bảng mở tính năng → **知道了**.
5. Trong trận → bấm **跳过**. **战斗胜利** → đếm trận thắng, quay lại bước 1.
6. Hết chương → về bản đồ thế giới (tự vuốt tìm chương mới). Chương cũ có dấu **有宝箱** → vào nhận nốt rương rồi quay ra.

`--no-chest` để tắt nhận rương.

## Khi nào tool tự dừng
- Đủ số trận `--max`.
- Về bản đồ mà kiếm vẫn ở ải cũ → coi như **thua** (không đánh lại vô ích).
- Bấm 挑战 5 lần mà không vào trận → có thể **hết thể lực**.
- 40 giây không nhận ra màn hình nào (`--idle` để đổi).

Mỗi lần dừng vì lỗi, ảnh màn hình được lưu vào `debug/` để xem chuyện gì xảy ra.

An toàn: tool chỉ bấm 挑战 khi bảng thông tin ải hiện đầy đủ, nên không bấm nhầm vào
bảng mua thể lực / nạp nguyên bảo đè lên.

## Thêm / sửa ảnh mẫu
Nếu game đổi giao diện hoặc gặp màn hình mới mà tool không nhận ra:

```powershell
python omg3q_auto.py --shot                       # lưu debug/shot.png
python omg3q_auto.py --grab ten x1 y1 x2 y2       # cắt vùng -> templates/ten.png
```
Toạ độ tính theo khung 1600x900 (mở `debug/shot.png` bằng Paint để đọc toạ độ).
Các file cùng tên gốc là cùng một nhóm: `swords.png`, `swords2.png`… đều được dùng để tìm kiếm.

| Nhóm mẫu | Ý nghĩa |
|---|---|
| `swords*` | biểu tượng 2 kiếm (ải tiếp theo) |
| `swords_top*` | chuôi kiếm khi ải nằm sát mép trên màn hình |
| `challenge` | nút 挑战 |
| `stage_dialog` | chữ 挑战次数 (xác nhận đúng bảng thông tin ải) |
| `skip_story` | 跳过剧情>> |
| `skip_battle` | 跳过 trong trận |
| `victory` | 战斗胜利 |
| `tap_close` | 点击任意空白区域关闭 |
| `hint_title`, `hint_challenge` | bảng 提示 战力碾压 và nút 挑战 trong đó |
| `got_it` | nút 知道了 (bảng mở tính năng mới) |
| `claim` | nút 领取 trong bảng thưởng rương |
| `map_chest*` | rương vàng trên đường đi (chưa mở) |
| `star_chest_empty*` | rương sao đã mở |
| `chapter_map`, `world_map` | nhận biết đang ở bản đồ chương / thế giới |
| `has_chest` | dấu 有宝箱 trên bản đồ thế giới |
| `defeat` (tuỳ chọn) | bảng thua — nếu thêm, tool sẽ nhận ra thua ngay |

Lưu ý: dùng tool tự động có thể vi phạm điều khoản của nhà phát hành; tự cân nhắc rủi ro tài khoản.
