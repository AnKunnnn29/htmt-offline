# HTMT Offline

Hai công cụ cá nhân dùng với game chạy trên BlueStacks:

| Thư mục | Nội dung |
|---|---|
| [`offline/`](offline/README.md) | Server Python chạy cục bộ cho "Hơi Thở Mặt Trời" 4.0.2 và các script vá APK trỏ về server đó |
| [`omg3q-auto/`](omg3q-auto/README.md) | Tool tự động vượt ải OMG3Q bằng ADB và nhận diện ảnh (OpenCV) |

Ghi chép kỹ thuật: [`FINDINGS.md`](FINDINGS.md), [`offline/FINDINGS.md`](offline/FINDINGS.md), [`X7_RESEARCH.md`](X7_RESEARCH.md).

## Những thứ không có trong repo

APK, dữ liệu trích từ game, keystore và file save không được đưa lên. Clone về thì cần tự chuẩn bị:

| Đường dẫn | Lấy từ đâu | Dùng cho |
|---|---|---|
| `textassets/` | Các bảng `db_*` trích từ `resources.assets` của APK (cách trích ghi trong `FINDINGS.md`) | Bắt buộc để chạy server |
| `apk_extract/assets/bin/Data/Managed/Metadata/global-metadata.dat` | Giải nén từ APK gốc | `offline/build.ps1` |
| APK gốc | Bản cài của bạn; sửa biến `$apk` trong `offline/build.ps1` cho đúng đường dẫn | `offline/build.ps1` |

`offline/server/state/` (save) và `offline/out/` (APK, keystore) được tạo khi chạy.

## Cài đặt

Cần Python 3. Riêng server chỉ dùng thư viện chuẩn.

```powershell
# tool OMG3Q
pip install opencv-python numpy

# script dịch ngược / vá libil2cpp.so (offline/re, offline/tools/tran)
pip install capstone keystone-engine
```

Dựng APK cần thêm JDK (`keytool`, `jarsigner`).

## Chạy server

```powershell
python offline\server\server.py
```

Biến môi trường tuỳ chọn:

| Biến | Mặc định |
|---|---|
| `HTMT_PUBLIC_URL` | `http://10.0.2.2:5000` (phải khớp URL đã vá vào APK) |
| `HTMT_HOST` | `0.0.0.0` |
| `HTMT_TEXTASSETS` | `textassets/` ở thư mục gốc |

Hướng dẫn đầy đủ (dựng APK, tường lửa, cài vào BlueStacks) ở [`offline/README.md`](offline/README.md).

## Lưu ý

Dự án cá nhân để học và chơi một mình, không liên quan tới nhà phát hành. Bản quyền game thuộc về chủ sở hữu tương ứng.
