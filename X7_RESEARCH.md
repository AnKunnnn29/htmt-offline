# Tài liệu bản x7game — Hơi Thở Mặt Trời (tra cứu 10/12/2026)

## 1. Bản x7game là gì
- Phát hành qua app/market x7game (x7sy.com / x7game.com), **mã game 16577** (một kênh khác dùng gid 17259 "Thanh Gươm Diệt Quỷ CN"; bản 2024 dùng gid 9844).
- Gốc Trung Quốc: **《拯救小宇宙》**, NPH 海南华尔菲科技有限公司. Bản x7 là dạng "BT/giảm giá" (折扣服).
- Dung lượng ~1,5 GB. Các YouTuber đăng video từ khoảng 01/2026, và video "#END" (tạm biệt game) đăng tháng 07/2026, khớp với việc bản đã dừng.
- **APK đang có (com.satquydoan.game.mobile 4.0.2) chứa đúng nội dung của bản x7.** Trong `db_heroes` có Zenitsu God Thunder, Tanjiro Demon, Akaza Hashira, Mitsuri/Rengoku/Shinobu Demon, Tengen Uzui Demon…, đều là các tướng mà video x7 nhắc tới.

## 2. Phúc lợi / nạp (theo mô tả video và trang 18183)
- "Tỷ lệ nạp giảm 99%" (0,1折), tiền nạp tính bằng **tệ (元)**, tỷ lệ 1 元 = 10 kim cương. Một số bản sau là 0,05折.
- Hằng ngày được phát "tệ" miễn phí: video "FREE 2 CỦ MỖI NGÀY… EVENT TẶNG PASS TỆ" (Wind Nguyễn); bản 0,05折 điểm danh nhận 3280 代金券/ngày.
- Tạo nhân vật nhận **phiếu nạp 1000 tệ**, kim cương màu, phiếu chiêu mộ cao cấp, "千抽" (1000 lượt quay).
- Đăng nhập 8 ngày được chọn 1 tướng SP. Nạp đầu được hộp chọn SP và UR. Server mới có gói mua thẳng tướng UR (继国岩胜 / Kokushibo).
- Tích nạp lịch sử (tự gửi thư, tính trước giảm giá) có 11 mốc từ 20.000 đến 3.000.000 元. Phần thưởng gồm gói chọn nguyên liệu, hộp thức ăn, đồng (10M→500M), EXP tướng (4M→200M), rương 秘文精华.
- Video tiêu biểu "100K TỆ NẠP UP ZENITSU GOD THUNDER 19 SAO" cho thấy tướng có thể lên tới **19 sao**.
- **Giftcode công khai** (dùng cho chức năng giftcode offline):
  - Nhóm X7: X7VIP9999, X7DEMON9999, X7HASHIRA, X7FB6666, X7FB6868, X7FB8888
  - Nhóm chung: ZENITSU, GACHA999, VIP9999, DEMON, SLAYER, Tanjiro, Hashira
  - Nhóm sự kiện: DEMONHUNTER41/42/44, X7M3WEEK1, X7WEEK2M3, M3X7WEEK3
  - Nhóm khác: vip000–vip999, vip648, xyzqdlb1–11, huahua01/02

  Phần thưởng cụ thể của từng code thì không tìm được.

## 3. Lối chơi (tổng hợp từ bài viết và tiêu đề video)
- Đội hình 6 tướng, đánh theo lượt, treo máy AFK. Hơn 100 tướng chia 4 hệ: Lửa/Gió/Nước/Quỷ (bản Trung là 烈火/流水/风雷/血鬼). Độ hiếm: SSR, UR, SP.
- Nuôi tướng bằng: trang bị, tăng sao, nâng kỹ năng, Thiên Phú (talent), Bảo Vật (artifact), Hơi Thở (breath arts), kích duyên/kích hệ, thức tỉnh.
- Các chế độ: vượt ải, tháp, Mê Cung, Luyện tập Hashira, Dinh Thự Tsuzumi, Nhiệm Vụ Sát Quỷ, Chuyến Tàu Cuối Cùng, Phong Ấn Quỷ, câu cá.
- PvP: Đấu Trường, Đấu Liên Server, All-stars. Bang hội: boss bang, chiến bang.
- Sự kiện thường thấy: 7 Ngày Luyện Tập, 8 Ngày Đăng Nhập, 100 lượt quay free, Đua top chiến lực, Đại Lễ (shop giảm giá, Mua Chung, Điểm Danh), Luyện Kiếm Thức.

## 4. Đối chiếu với dữ liệu trong APK
| Có sẵn trong client | Phải tự làm ở server offline |
|---|---|
| 289 tướng (`db_heroes`): sao, hệ (light/forest/abyss/dark), class | Kho tướng/đồ của người chơi, lưu file |
| VIP 18 cấp (`db_vip`, mốc cao nhất 6.000.000 điểm) | Điểm VIP: tặng sẵn hoặc cộng khi "nạp giả" |
| Kỹ năng, buff (`db_hero_skill`, `db_buff`/`db_debuff`) | Mô phỏng trận đánh (server tính, client chỉ phát lại) |
| Ải 1-1→68-50, 31.919 quái, 1.401 tầng tháp | Tính thắng thua, rơi đồ theo `loot_*` |
| Tỉ lệ gacha (`db_summon_rate`, 6 pool) | Quay gacha, bảo hiểm (pity) |
| Talent, bảo vật, breath arts, pet, skin, câu cá, all-stars | Logic cho từng tính năng (ưu tiên làm dần) |
| Danh sách gói nạp (`htng.pack.1…100`, thẻ tháng `htng.mc.5/10`) | Shop, gói nạp: mua miễn phí trong bản offline |
| — | Sự kiện (config 113), thư, nhiệm vụ ngày, giftcode |
| — | Bot cho Đấu Trường, Liên Server, bang hội, xếp hạng |

## 5. Giới hạn
- Không xem được video. Chỉ đọc được tiêu đề và mô tả; phụ đề tự động không lấy được.
- Bảng giá shop, nội dung từng sự kiện và phần thưởng giftcode của bản x7 nằm ở server (đã ngừng), nên chỉ **làm gần đúng**: lấy số liệu công khai ở trên, phần còn thiếu thì lấy từ bảng có sẵn trong client.

## Nguồn
- YouTube (tiêu đề và mô tả):
  - VLe1qLJmO8E — SunCute
  - FXzjNPMaiJ4, nH-wK_emEGA — Wind Nguyễn
  - 3JFshGmGqnM, DLhHEquNfI4, xOpg-0i6GKY — DynaMaxPoke
  - 7JezB9WqGGM, tQ5mkgp-8dc — DTPuu
  - IzucBWK8gQ0, lKG1ZH25UgI — các video "#END"
- 18183.com:
  - btsyzq/zx/8746173
  - btsyzq/btyx/8746093
  - down/8924342
  - down/8931734
- Bài giới thiệu game: hoithomattroi.vn, momo.vn, fptshop.com.vn, 2game.vn
