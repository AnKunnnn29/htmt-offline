# Hơi Thở Mặt Trời — bản offline (chỉ mình chơi)

Bộ này gồm: APK đã sửa để trỏ về server trên máy bạn, và một server Python chạy cục bộ.
Đây là **khung đầu tiên để test** — đăng nhập + khung mạng đã xong; từng tính năng (shop, trận
đánh, gacha…) sẽ bổ sung dần theo lỗi thực tế khi bạn chơi.

## File đã có sẵn
- `E:\HTMT-offline.apk` — APK đã sửa + ký (trỏ về `http://192.168.1.115:5000`). Không để trong
  `out/` vì nặng ~1,9 GB; `build.ps1` sẽ tạo lại `out/HTMT-offline.apk` khi cần (cùng keystore).
- `../textassets/` — các bảng `db_*` của client mà server đọc.
- `server/server.py` — server offline.
- `build.ps1` — dựng lại APK nếu đổi IP/port.

## Bước 1 — Kiểm tra IP máy
Server trỏ sẵn về **192.168.1.115:5000**. Nếu IP LAN của PC khác, mở PowerShell gõ `ipconfig`,
lấy dòng **IPv4 Address** (vd 192.168.1.x), rồi dựng lại APK:
```powershell
powershell -ExecutionPolicy Bypass -File build.ps1 192.168.1.115:5000
```
và sửa dòng `PUBLIC_URL` trong `server/server.py` cho khớp.

## Bước 2 — Mở cổng tường lửa (quan trọng)
BlueStacks phải vào được server trên PC. Mở PowerShell **quyền Admin**:
```powershell
New-NetFirewallRule -DisplayName "HTMT Offline" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 5000
```

## Bước 3 — Chạy server
```powershell
python "<thư mục này>\server\server.py"
```
Để cửa sổ này mở trong lúc chơi — mọi request của game sẽ hiện ở đây (dùng để báo lỗi cho mình).

## Bước 4 — Cài APK vào BlueStacks
1. Gỡ bản game cũ `com.satquydoan.game.mobile` (chữ ký khác nhau nên phải gỡ trước).
2. Kéo thả `out/HTMT-offline.apk` vào BlueStacks, hoặc:
   `"C:\Program Files\BlueStacks_nxt\HD-Adb.exe" install -r out\HTMT-offline.apk`

## Bước 5 — Đăng nhập offline
SDK đăng nhập thật (Grep/Facebook) không chạy offline. Vào bằng **đăng nhập Game ID**:
- Ở màn đăng nhập, mở bảng ẩn (nút hidden `PanelLoginCheat`), chọn tab **Gosu**, nhập một
  Game ID bất kỳ (vd `100777`) rồi bấm đăng nhập bằng ID.
- Nếu không thấy bảng ẩn, đây là việc cần tìm cách mở — **báo lại cho mình kèm ảnh màn đăng nhập**.

## Khi gặp lỗi
Chụp/gửi mình:
1. Thông báo lỗi trong game (mã lỗi nếu có).
2. Toàn bộ dòng log trong cửa sổ server lúc đó — nhất là dòng
   `service <id> [...] (CHUA co handler ...)`: đó chính là tính năng cần mình viết tiếp.

## Chi tiết kỹ thuật
- Client gửi protobuf qua `HTTP PUT` tới server game; mình giải mã `RequestData` và trả `ResponseData`.
- Server hiện trả về `ENTER_SERVER` (100) và `REQUEST_CONFIG_DATA` (113) cơ bản, các service khác
  trả rỗng + ghi log. Dữ liệu bảng (tướng, ải, VIP, tỉ lệ gacha…) đã có sẵn trong client; phần
  server quyết định (trận đánh, gacha, shop, sự kiện, bot) sẽ viết dần.
- Không cần `zipalign` vì native lib trong APK gốc vốn không căn chỉnh (được giải nén khi cài).
- Ký bằng `jarsigner` (v1), BlueStacks Android 9 chấp nhận.
