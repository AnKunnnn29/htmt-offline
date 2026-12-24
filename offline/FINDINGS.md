
## 2026-12-14 — Test trong game toàn bộ tính năng mới (lỗi → sửa)
- Level Max (471) làm client đơ: server trả CV, client parse LCV → trả LCV [level,tier]/RECEIVED/4 số 0.
- Level Max chỉ tới 80: Lua đếm thiếu 1 bậc → server tự tính bậc cần cho cấp đích.
- 267/264 thiếu handler → ArgumentOutOfRange ở ParseDataEpicEquip mỗi khung hình → trả [0] (khóa).
- 473 (skin star) và 15 (đồ họa) trả generic → LuaException màn chính → 473 trả bộ ba, 15 trả [-1].
- Vượt ải: client gọi cổng 443 /eventInfoHomeScreen → server mở thêm cổng 443 trả {"icons":[]}.
- 996 trả 1 vector → "Coming soon" cho Hơi thở khởi nguyên → 8 nút, id 6 mở.
- 1044 trả 2 vector thay vì 10 → dòng 2–5 hiện "+21356" → 5 lớp × (hiện tại, kế tiếp).
- 12/13 cache client: lưu player['client_cache'].
- Khí thuật: BABreathArtMainUI đọc eventList[1] của loại sự kiện 20250310 → thêm sự kiện "Gói Khí linh".
- Đá tướng 232/235 thiếu aString → ArgumentOutOfRange lặp → 232 trả [mô tả mới, mô tả chờ], 235 trả [mô tả chờ].
- Mô tả đá không hiện: HeroStoneModel.parseDesc đọc 1 object {clazz,faction,point} chứ không phải mảng → gộp.
- HfxGermaSkillOfHero line 94: PbHero.info (trường 11 = [m_CanGerma, 16 cấp Quỷ Họa Ấn]) rỗng → mặc định [0]+[-1]*16.
- Chỉ số tướng không đổi: point < 20 phần tử nên client không ghi đè → gửi đủ 120 phần tử,
  [0..3] = db + bonus mọi hệ (pbwire.display_points, bonus = battle.team_from_player − Unit gốc).
  Chưa tính tăng theo cấp/sao (thang db khác thang trận).
- Màn chính chỉ có Túi đồ/Tướng: không phải lỗi, nút bị khóa theo nhiệm vụ chính (Chợ ≥9, Làng rèn ≥14...) và ải (Thú ≥80).
- Hơi thở khởi nguyên: kỹ năng thật nằm ở db_hero_skill__30172 id 500000–500023 (db_ob_skill_config tham chiếu 500004/500010):
  chủ động 500000–500011 (Đá/Sấm Sét/Sương Mù [1..4]), bị động 500012–500023 (Nước/Gió/Lửa [1..4]); bậc mở ở cấp 1/10/20/30.
  Chỉ số mỗi cấp không có trong client (prefab mẫu "+21356") → đặt +700 Công / +7.000 HP mỗi cấp, cộng thẳng, mọi nghề.
- Kỹ năng khởi nguyên trong trận (battle.py): thêm lớp buff (atk/armor/speed/pen/anti_pen/pierce/true, hết hạn theo hiệp),
  khiên, choáng (mất lượt), chỉ số phụ trên Unit (xuyên thủ, ST kỹ năng, giảm ST chí mạng, miễn chống, giảm ST, ST chuẩn).
  calc_damage giữ nguyên công thức cũ khi các chỉ số = 0 (test: 5 seed giống hệt engine cũ).
  Hiệu ứng đầu hiệp (nộ, máu) được gắn vào lượt đầu tiên của hiệp để client phát lại. ST DOT / Giảm ST DOT chỉ lưu (engine chưa có DOT).
- Popup "Quà nạp lần đầu": client gọi /events/itemAccumulatedRewards/userId/{uid}/eventId/5090, đọc accumulatedRewardList[0..2]
  → trả sự kiện 3 ngày (chỉ hiển thị, không có nạp). Trước đó trả eventList rỗng → ArgumentOutOfRange ở PopupFirstPurchase.LoadEventData.
- Bảo vật / Trấn: db_item_baovat effectN = [{faction, clazz, [hero_avatar], point:[id,val,...], [skill]}].
  Dòng có hero_avatar = TRẤN (72 bảo vật, chỉ kích hoạt khi đúng tướng có avatar đó).
  faction/clazz dùng đánh số PointModel (server): CLASS mage1 warrior2 priest3 ranger4 assassin5;
  FACTION shadow1 abyss2 fortress3 forest4 dark5 light6. Bằng chứng: clazz 2 hiện "Kích hoạt với vai trò: Tiên Phong".
  artifact.py/hstone.py trước đây dùng nhầm HeroClass client → dòng theo nghề/hệ khớp sai tướng. Đã sửa.
- Chỉ số phụ (battle.POINT_ATTR, theo PointModel + db_point_view num_rate): 4 Nộ (cộng thẳng), 5 ST kỹ năng, 8 Chí mạng (0.05%),
  9 ST chí mạng (0.05%), 10 Xuyên thủ, 95 Kháng xuyên thủ, 13 ST chuẩn, 11 Miễn chống (chống khống chế),
  1100 Xuyên miễn chống, 12 Giảm ST (≤70%), 98 Miễn ST (xác suất miễn hoàn toàn, ≤80%), 1104 Kháng chí mạng,
  50 Giảm ST chí mạng, 1107 ST DOT / 58 Giảm ST DOT / 52 Nhận hồi máu (chỉ lưu). 100–103 = Công/Thủ/Máu/Tốc %.
  Module có extra_points(player, h) (artifact, origin) → vào trận (_apply_points) + mảng point hiển thị (vị trí = id).
- Kỹ năng trấn: đã mô phỏng (skills.py, phần "hiệu ứng thêm" sau "Cường hóa ...").
- 2026-12-14 (tiếp): 472 HERO_SELECT_SKIN [uid, skin] → lưu h['skinUse'] (PbHero.skin trường 13 → m_SkinIdActive); client không đọc phản hồi, tự gọi 207.
- 254 ITEM_SUMMON [loại, mã, số, (chỉ số chọn)] (itemuse.py): mở rương/ghép mảnh → CV aLong = RECEIVED. 269 ITEM_SPECIAL_LIST [mã] → LCV v0 (preview, 1 chuỗi/mục), v1 (1 cờ/mục).
  Mảnh tướng: chữ số cuối mã = hệ (2 Lửa=abyss, 4 Gió=forest, 5 Nước=dark, 6 Quỷ=light, 0 = mọi hệ), sao = star.
  merge_received trước đây dừng khi gặp mục tướng (5)/exp (4) → đã thêm.
- Huy hiệu (badge.py): 370 INFO / 371 LIST / 372 EQUIP [id, ô] / 373 UP_STAR [id]; db_badge effects theo cấp, item_unlock = giá từng cấp.
- Bảo vật 99995–99999 "Test AD" là đồ test của nhà phát triển (không có chỉ số) – không nên phát.
- Huy hiệu: chỉ cần SỞ HỮU là cộng chỉ số cho mọi tướng (badge._points duyệt pl['badge']['own'], không theo ô đeo).
- Skin (skinstar.py): 473 STATUS → bộ ba [skinId, sao, saoĐangDùng]; 474 UPGRADE [skinId] → [skinId, saoMới, RECEIVED];
  475 STAR_CHOOSE [skinId, sao]. Dữ liệu db_hero_skin__30373 (point = sao 0, point1..5), db_skin_collection
  (item_use_id, number_required[sao]). Skin thuộc tướng theo db hero.skin_id; sở hữu = có vật phẩm skin hoặc đã nâng sao.
- TRẤN – giới hạn client: DbManager.addEffectToArtifact (C#) chỉ đọc point/faction/skill/clazz, KHÔNG đọc hero_avatar
  → PointModel.hero_avatar = 0 → getPointDesc không in "LBL_ACTIVE_POINT: <tướng>". Dòng trấn hiện như dòng thường.
  Muốn hiện điều kiện phải sửa APK (asset db hoặc libil2cpp). Server vẫn lọc đúng tướng theo hero_avatar.
- Bảo vật chỉ có dữ liệu tới sao thấp hơn (vd 131 chỉ sao 1–6): lấy mức sao cao nhất có dữ liệu.
- VÁ APK (2026-12-14): libil2cpp DbManager.addEffectToArtifact @0x22b3868..0x22b3974 viết lại gọn (lấy arr[i] 1 lần)
  để thêm đọc "hero_avatar" (GOT 0x494bed8 → slot 0x4abbc28, khởi tạo qua 0x1e66c28) → PointModel.hero_avatar (+0x18).
  getPointDesc khi đó in "LBL_ACTIVE_POINT: <tên tướng>". Script: offline/tools/tran/ (patch_tran.py, repack_lib.py).
  APK: offline/out/HTMT-offline-tran.apk = E:\HTMT-offline.apk + lib vá, ký cùng htmt.keystore (cài đè -r được).

## Sự kiện "Triệu hồi Kiếm sĩ" (kiemsi.py)
- Client: ESL2SummonLimit (EventConstants.EVENTS_SUMMON_LIMIT_2 = 2023122702, game-server event id 3), tab 9 của EVGSkinRoot.
- Lối vào: icon `/eventInfoHomeScreen` type 2023122702 → EventMain → EVGSkinRoot; `/config/userId/{uid}` ẩn/hiện tab (chỉ bật Kiếm sĩ).
- Proto: 312 danh sách sự kiện game-server, 313 info, 314 chọn tướng mong muốn, 315 triệu hồi x1/x10 (vé 101).
- HTTP: `/ev/kiemsi/packs/{eventId}/{uid}` (gói đổi vé bằng Ruby, fromItem [13,giá]), `/ev/kiemsi/buy/{eventId}/{uid}/{pack}/{times}`.
- Pool: 66 tướng rank 6 bản 5 sao đã ra mắt. Tỉ lệ: mong muốn 20%, tướng khác 50%, vật phẩm 30%; bảo hiểm 30 lần.
- Gói vé Kiếm sĩ (theo yêu cầu): 200/150/100/50/20/10/5/2/1 Ruby → 270/195/125/60/23/11/5/2/1 vé (id 1 = gói 200 Ruby, client sắp theo id).

## Sự kiện "Quà tiêu Ruby" (events.py, id 9, template 102 Tích lũy, danh sách loại 1)
- Đếm: econ.grant mỗi khi Ruby bị trừ → `player.events.ruby_spent` (tính từ lúc cài, chỉ Ruby; KC/vàng không tính).
- 13 mốc 10 → 5000 Ruby (RUBY_MARKS), quà gửi Hộp thư; có tướng Muzan/Kokushibo/Yoriichi/Michikatsu/Muzan Kibutsuji/Hantengu + rương tùy chọn.
- Không có dữ liệu quà từ server sự kiện cũ (server riêng) → tự tạo.

## Rà soát chỉ số (14/12/2026)
- Hiển thị chỉ số tướng = cùng đường tính với trận (pbwire.display_points → battle.team_from_player).
- battle.py: thêm 6 Chính xác / 7 Chặn (chặn giảm 50% ST, tối đa 75%), 72 Hút máu (× 52 nhận hồi máu), 1118 Kháng ST chuẩn,
  42/61 Miễn/Kháng choáng, 49 ST vào mục tiêu bị choáng, 35–39 ST vào nghề, 65–69 Giảm ST từ nghề, 28/29/89/1116 Giảm ST từ hệ,
  91/1105 Tăng/Giảm ST PVP (chỉ khi 2 bên là người chơi; bot đấu trường được đánh dấu is_player).
  Chưa có cơ chế: câm lặng, hóa đá, đóng băng, tàn phế, DOT (40/41/43/59/62–64/110, 44–48…) → Unit.ignored.
- gem.py (Cổ ngữ): hiệu ứng bộ có chỉ số phụ trước đây bị bỏ; bộ (Cực) mốc 4 THAY mốc 2 (không cộng dồn). gem ∈ POINT_MODS.
- Chỉ số gốc từng viên ấn do server cũ sinh; client không có bảng. Theo mô tả người chơi (bản gốc): đủ 4 chỉ số cơ bản
  + số dòng thêm = phẩm (Đỏ 6 dòng), dòng thêm gồm % và chỉ số phụ → gem.BASE_LINES/EXTRA_LINES/Q_FACTOR (giá trị tự cân).
  Đá cũ (không có `v`=GEM_VER) được sinh lại trong gem.gems(), cố định theo seed 'gem-{uid}-{id}'.

## Rà soát 2026-12-14
- Sửa: Trang bị nay cộng % Công/Thủ/Máu/Tốc (100..103, trên chỉ số gốc) + chỉ số phụ (ST kỹ năng, Chí mạng, Xuyên thủ,
  Kháng xuyên thủ, Giảm ST chí mạng...) qua equip.points_of/extra_points. Trước đó chỉ cộng 0..3 (Muzan thiếu +58% Công, +30% Máu).
- Sửa: Hồn thạch, Huyết thuật, Quỷ ấn thêm extra_points (chỉ số phụ); Quỷ ấn cộng cả % 100..103. battle.POINT_MODS =
  artifact, origin, badge, skinstar, gem, equip, hstone, bloodspell, demonseal.
- Log cũ: JSONDecodeError khi đọc save (đã hết nhờ save nguyên tử) và UnicodeEncodeError khi in log (đã reconfigure utf-8).
- Chưa làm (client có gọi): Pet 360–366 (có db_pet, db_pet_upgrade), Kiếm đạo 1059–1069/1123, Thông thạo tướng 270–273,
  Kỳ ngộ KN 1045–1050, Từ điển tướng 605, Avatar/Khung 111/112/134/135, Đổi tên 110/133, Phân giải tướng 209,
  Kỹ năng bang 3 282/283, Trang bị đặc biệt 264–268, Tháp 2 581–586, Hầm ngục 500–510, Tửu quán 222–229, Vực sâu 795–813.

## Kỹ năng riêng trong trận (2026-12-14) — skills.py + engine.py
- Client không có công thức kỹ năng, chỉ mô tả (db_hero_skill__30172 tiếng Việt). skills.py dịch câu mô tả thành luật
  {trig, chance, once, acts}: trig = active / static / normal / attack / crit / hurt / block / death / lowhp / enemy_death /
  ally_death / any_active / ally_active / enemy_active / ally_attack / self_active / battle_start / round_start /
  round_end / round_n / active_extra (trấn). acts = dmg, normal_dmg (thay đánh thường), ctrl, dot, heal (HOT nếu có lượt),
  shield, energy, buff/steal, weaken, cleanse, cond_bonus, vs_class_dmg.
- Nguồn: active/passive1..3; Quỷ Hoa mở kỹ năng k → UpgradeVoidSkillData void_* thay kỹ năng k; trấn (artifact skill
  có hero_avatar); Thiên phú talent.skills; sao cánh db_e_skill (ESKILL_FIXED cho câu đặc biệt).
- Độ phủ câu: tướng 75% (1051/1410), trấn 73%, Quỷ Hoa 68%. Chưa có: các "dấu ấn" riêng (Huyết Ấn, Lôi Ấn, Tình Yêu…),
  hồi sinh (chưa rõ định dạng IMPACT_REVIVE), bất diệt, né kỹ năng.
- engine.run: hiệu ứng hiển thị bằng typeForClient 2 (id = displayId, info [db_battle_effect id, lượt còn lại; 0 = gỡ]):
  50 choáng, 51 câm lặng, 60 hóa đá, 62 đóng băng, 73 tàn phế, 72 sợ hãi, 66 suy yếu, 52/53/54 đốt/chảy máu/độc, 65 HOT,
  buff 1..16 (+1000 = giảm). Cuối hiệp: lượt hệ thống team 0 (DOT hitType 3, HOT, cập nhật icon).
- Hàng trước = ô 0..2, hàng sau = 3..5 (BattleFieldPositions: tâm sân = ô 2, tâm đội = ô 5).
- battle.simulate → engine; lỗi → simulate_basic (bản cũ), battle.LAST_ERROR. battle.SKILLS_ON = False để tắt.

## Linh thú (Pet) — 2026-12-14
- Module `server/pet.py`, service 360–366. Mô tả định dạng gói tin ở đầu file (đọc từ ISIL: PanelInitData, MonsterScene, PanelPetLevel/Buff/Ruin, PopupPet).
- Lưu ở `player['pets'][id] = {lv, tier, sk[4], ru[3]}`, chi phí đã tiêu ở `player['pet_spent']` (dùng để hoàn khi tái sinh).
- Vật phẩm: 11 Cá (MONSTER_SOUL, lên cấp <180 + tiến hóa), 2091 Đĩa tôm chiên (lên cấp ≥180), 12 Chả cá xoắn (CHAOS_STONE: kỹ năng bị động, di tích <60), 2090 Tôm (di tích ≥60). Kích hoạt tốn fee_unlock KC.
- db_pet_upgrade là dict → pet.cfg() đọc bản phiên bản mới nhất (30564: cấp tối đa theo bậc 30/60/90/240).
- Đội hình gửi [6 tướng, petId]: 304 a_long[:7], tháp a[:7], đấu trường a[1:8]. battle.Team(list).pet.
- Hào quang pet (cộng cho cả đội): tổng 4 kỹ năng bị động (hp/atk/spd phẳng; armP %thủ; brk xuyên; hit chính xác; trueAtk ST chuẩn; miss→đỡ đòn; sklP ST kỹ năng; crit; critTime ST chí mạng, đơn vị 0.1%).
  Di tích: TỰ ĐẶT +0.2%/cấp công / máu / thủ (client không có bảng chỉ số di tích).
- Trong trận: PbBattleResult field 13/14 (atkPet/defPet), lượt pet = team, position 6 (+1 = PET_POSITION_ID 7), skillIndex 0.
  Nộ khởi đầu 50, +50 cuối mỗi hiệp, đủ 100 ra chiêu. Chiêu = db_hero_skill (active_skill + cấp − 1), sát thương cố định theo mô tả (pet.parse_skill).
- Save thật: đã mở đủ 7 pet (cấp 1, bậc 0). Backup: state/player_100777.backup-truoc-pet-20261214-124154.json.
- VÁ APK sắp xếp tướng (2026-12-14, tools/tran/patch_sort.py, áp lên lib đã vá trấn):
  CollectionHeroHelper.SortListHeroesByPower @0x206e300 viết lại: lấy SettingManager.GetFormationCampaign() 1 lần,
  tạo Comparison<HeroModel> mới với target = đội hình (null → <>c.<>9 như gốc), method = <>c.b__0_0.
  b__0_0 @0x20715d4 nhảy sang vùng trống PanelFormationTest.GetHeroesFormation @0x2236f54 (chỉ màn test dev dùng):
  key = GetPower(h) + (GetIndexTeam(h.m_HeroId) >= 0 ? 2^50 : 0), giảm dần → tướng đội Vượt ải lên đầu.
  Ảnh hưởng mọi nơi gọi SortListHeroesByPower (Danh sách tướng, chấm đỏ top 6, vài popup Lua chọn tướng).
  Lưu ý: GetPower trả mp_PowerFromServer (+0x108) nếu > 0, ImportFromPbHero không ghi trường này.
  APK: offline/out/HTMT-offline-sort.apk (E:\HTMT-offline.apk + lib vá trấn + sắp xếp, ký htmt.keystore).

## CÂU CÁ + BỂ CÁ (server/fishing.py, 2026-12-14)
- Vào từ Khu vực đặc biệt: 996 nút id 1 (game.SPECIAL_OPEN thêm 1) -> SCENE_RES_ISLAND (ILSceneHome).
- Client gửi 950/952/951/955/1104 khi vào. Định dạng phản hồi đọc từ ILPanelHomeUI.processKEvent, ILPopupFishingGear,
  ILPopupLevel, ILPopupBag, ILPopupLibrary, AquariumPopup (chi tiết ở docstring fishing.py).
- 958 IL_FISHING [mồi, ôĐặcBiệt (Space_ID 1..6, -1/nil ngoài vùng), %thời gian trúng khung 0..100].
  v1.aLong[0] = 0 -> client báo "trượt". Cá: [id, mã, kích thước, bể, *main_point].
- 1105 gửi ListCommonVector: game.dispatch_action chỉ giải CommonVector -> fishing._parse_lcv đọc game.LAST_RAW.
- 16 CLIENT_PACK dùng chung (TPH top power hero) -> fishing bọc handler cũ, chỉ trả 'ConfigFishing:aquarium'.
- 128/121/122 cửa hàng: shop.py mã 16 (giá Xu Cá 1064 - ILShopItemInfo lấy GetFirstItemConsumable).
- Tài nguyên client: 6 đảo (Map1..6), 13 thuyền (Ship_1..13), 2 bể (bg1, bg2), 6 Space_ID.
- Không có bảng cấp/giá của server gốc -> tự đặt: cấp tối đa 30, đảo mở cấp 1/3/6/10/15/20, thuyền i mở cấp 2i-1,
  năng lượng tối đa 300 (+1 / 12s, 10 / lần câu), đồ câu cấp tối đa 20 (+1%/cấp, trả Ngọc Trai 1065).
- Cá trong bộ đang chọn của mỗi bể cộng main_point cho MỌI tướng (battle.EXTRA_MODS / POINT_MODS 'fishing').
- Test: scratchpad/test_fishing.py (chạy trên bản sao save).

## XEP TRAN VUOT AI + THUC TINH (2026-12-14)
- Loi Xep tran Vuot ai (ten "1234567", tuong khoa): HeroesFormation.GetPower (doi co pet) doc HeroModel.addPercent[0..3]
  (PbHero field 26, float) = he so nhan chi so pet. Server khong gui -> list rong -> ArgumentOutOfRange.
  Sua: pbwire.enc_pbhero luon gui addPercent = [1,1,1,1] (<=1 = cong chi so pet binh thuong).
- Thuc tinh (o sao canh 11..15, eskill.py): tuong du sao tu mo, chua chon -> mac dinh DEFAULT_PICK (eskill.effective,
  gui o PbHero.skills field 12). apply_battle chay SAU CUNG trong battle.team_from_player: % Cong/Mau cua noi tai +
  he so AWAKEN_MULT (2.0) moi o da mo nhan tren TONG chi so (15 sao = x32). Hien thi (display_points) tinh theo do.
- Doi noi tai Thuc tinh: chi so phu (4 giam ST chi mang, 5 giam DOT, 6 nhan hoi mau, 13 mien chong, 14 giam ST)
  -> eskill.extra_points (battle.POINT_MODS) nen hien tren bang chi so. skills.rules_for bo qua cac noi tai trong
  eskill.HANDLED (truoc day % cong/mau bi cong 2 lan trong tran). Noi tai 7,8,9,10,11,15 la hieu ung trong tran.
- 243 HERO_PICK_ESKILL: client gui nhom 1-BASED (log 'Set skill active 3-1' -> req [uid, 4, 1]); PbHero.skills 0-based.
  eskill.h_pick tru 1. Truoc do lua chon bi ghi lech sang nhom ke ben (tuong 1184 da sua tay trong save).

## BOT DAU TRUONG MANH (arena.py, BOT_VER 2)
- Doi hinh top tu du lieu: moi he 6 tuong hang 6 dang db star 10 luc chien cao nhat (>=1 Tien phong dung dau, >=1 Ho tro).
  Top 12 bot = doi hinh top 4 he; bot duoi = bien the (6/9 trong top 12 cua he).
- Tuong bot build qua battle.team_from_player voi 'nguoi choi ao' (chung he cuong hoa toan tai khoan cua nguoi choi):
  15 sao, bac 6, Thuc tinh, set VIP + than khi TRAN 12 sao (_bot_gear). Cap 260..330 va he so chi so 0.6..3.2 theo diem.
- Do bang mo phong (doi phong thu nguoi choi): ngang diem minh thang ~3-4/6, top 10 ~1-2/6, day bang 6/6.
- Bot cu (v1) tu nang cap khi vao Dau truong, giu nguyen diem.

## SKIN TOAN TAI KHOAN + GIAM LAG (2026-12-14)
- PbHero.skins (field 23) = HeroModel.m_ListSkinIdUnlock (ImportFromPbHero AddRange pb+0xa8). HESHeroEffectSkinView:
  the skin co mau + nut nang sao chi khi skin nam trong list nay. pbwire gui skinstar.hero_owned.
- skinstar._points: MOI skin so huu (theo sao) cong cho TOAN BO tuong, khong can mac.
- Lag: moi request doc+ghi ca save. 15000 ca -> save 1.5MB, 952 = 245KB, be ca dung 15000 o. Giam 10 ca/loai (1500)
  + save JSON gon (separators) -> 166KB (doc 6ms, ghi 4ms). Client da tu goi 207 khi dong popup nang cap (751/232).

## MO KHOA HASHIBIRA INOSUKE + DON TUONG TRUNG (2026-12-14)
- gamedata.EXTRA_RELEASE {540,541,542}: db_heroes de release 0 nhung du ky nang (2909-2912), hinh (540/ava_540/
  hbm_540/skill_540 trong datapack.unity3d; thieu thumb_540), set VIP 385-388, ghep (db_hero_fusion 171), link 176.
  Khong co than khi TRAN cho avatar 540. Client tu loc release o vai cho phu (FVPopupSelectHero).
- Don tuong trung: moi heroId giu 1 ban (uu tien dang trong doi hinh / da dau tu / luc chien), chuyen germa,
  demonseal equip/aequip, gem.hero sang ban giu; sua arena.defense, bloodspell.heroes. 302 -> 112 tuong.
- Ca: chi giu pham 4 (Su thi) + 5 (Huyen thoai), bo rac type 0 -> 220 con (22 loai x 10).
- VONG QUAY TRAN = tab Sieu cap (344/324/325, xu 13): game chi co 2 giao dien vong quay. lucky.CONF[1]['tran']:
  8 o = 8 tran khac nhau (36 loai, bao vat 6 sao id<10000 hoac than khi id+10000 sao 7..12, sao cao hiem hon),
  lam moi 10 KC. State cu tu doi khi lucky.super.v != CONF[1]['tran'].
- (cap nhat) Tab Sieu cap doi tu tran sang BAO VAT VIP DO: lucky.red_ids() = ten #FF4000 '(Cuc)', 54 ma / 12 loai
  (Song Linh Kiem, Loi Dinh Kiem chua co ban than khi -> chi 6 sao). CONF[1]['tran'] = 3. tran_ids() van con.

## Loi PK "danh khong mat mau / +0 HP" (2026-12-15)
- PbEffect.info (Int64) client BattleHitInfo.setHitData: [id, hpMoi, ST, hitType, khienConLai, chan, ?, ne, batTu, tuSat, mienST].
  id 3/344 = HOI MAU (BicChangeHp -> heroGotHealing), con lai = trung don. Engine cu gui ST = 0 (khien hut het / mien ST)
  voi id 3 -> client hien '+0 HP'. Sua: engine._hp(hit=True) luon 1003, gui khien con lai + co chan / mien ST;
  so ST hien = ca phan khien do (mau van dung).
- Mien ST (98) cong don 140-230% -> tran 80% => 4/5 don vo hieu. Doi battle.immune_chance: 25% x v/(v+1).
- (DE SAU) Inosuke thieu anh: client log 'Hero thumb/head not found for avatar: 540'. Khong co Sprite 540 (head 128x128)
  / thumb_540 (316x160) trong datapack. Phuong an: cat mat na heo tu atlas Inosuke_sence (scratchpad ino_head_540.png /
  ino_thumb_540.png), them muc ResourceManager (globalgamemanagers trong data.unity3d: '_pack2/herohead/540', thumb) +
  Texture2D/Sprite, dong goi lai APK (htmt.keystore o offline/out) va cai de. Mo hinh 540/Ava_540 van nap duoc.

## Bot v3 + Co ngu VIP (2026-12-15)
- arena BOT_VER 3: tuong bot cap 330 (BOT_LV), 15 sao bac 6, set VIP + tran, Thuc tinh (skills) + Thien phu (cap max,
  bang/skill ngau nhien co dinh theo bot), Quy Hoa An full, Co ngu = bo cua tuong nguoi choi cung vai tro, ca doi
  trong Huyet chu. Bo Inosuke (EXTRA_RELEASE) khoi pool bot (thieu anh). Mul van 0.6..3.2 (mo phong: bot gan diem
  thang phan lon, bot thap / bi khac he thua).
- Luc chien doi thu: client hien PbUser.power kieu int32 -> > 2^31 thanh so am. arena gui min(INT32_MAX, ...).
- Co ngu VIP theo vai tro (scratchpad vipgems.py): DPS (sat thu/chi huy/tho san) bo 23 Cuong Cong (Cuc) 6 dong 100% Cong;
  Tien phong 25 Thang Hoa (Cuc) 6 dong 100% Mau; Ho tro 24 Nhanh Nhen (Cuc) 6 dong 50% Toc. Kham Bo 1, bo cu -> o trong.
- Bot v4: 119 COMMON_GET_PLAYER_LINEUP [userId, 4] -> PbUser (PopupPlayerInfoLua; truoc la generic rong -> 'Playername').
  Avatar bot [0 (TYPE_AVATAR.HERO), avatar 1 tuong trong doi]. 50 doi khac nhau (top 4 = doi manh nhat moi he,
  con lai 1/2 cung he ngau nhien, 1/2 hon hop). Co ngu bot = an ao q6 gem.roll_base (luat game), 4+2 an 2 bo (Cuc)
  hop vai tro (GEM_SETS_ROLE), khong ghi vao save. Mul 1.0..5.0.
- Skin trong tran: PbBattleHero.skin = field 5 (truoc gui 0 -> vao tran khong mac skin). battle.team_from_player dat
  u.skin = h.skinUse; bot mac skin ngau nhien (arena._bot_skin, 60% neu tuong co skin) ca trong PbTeamHeroInfo.skin (6).
- Max Thien phu / Khi thuat / Quy an (scratchpad max_ds_br_tal.py, backup player_100777.backup-truoc-thien-phu-*):
  75 tuong 15 sao: Thien phu cap 50, sao 6 (addLevel 270 -> cap tuong 600, da len 600), bang theo vai tro
  (Sat thu/Phap su/Xa thu = bang 1 Cong, Tien phong = bang 2 Thu, Ho tro = bang 3 Toc do). 17 khi thuat cap 15 sao 15,
  trien khai 6 hoi tho rank 3. Quy an: 74 an 5 sao, 500 moc kho, dung ngo 60, moi tuong deo 6 an rank 4 + 6 o dung ngo.
  Bot: BOT_LV 600, thien phu sao 6 / addLevel 270. Chua co trong engine: thien phu 210019/210028 (bang 1),
  210023 (bang 2), 210044 (bang 3) -> chi hien thi.
- Thien phu thieu hieu ung -> skills.TALENT_FIXED (uu tien hon parse): 210019 Lien Xa (dung No: +30% Xuyen thu 3 luot),
  210028 Chinh Phuc (engine u.vs_hp_gt: +30% ST len muc tieu Mau toi da cao hon), 210023 Hoa Ve (dung No 50%: +30% giam ST
  2 luot), 210044 Doc Duoc (dau tran: dich Mau toi da cao nhat dmg_red -25% = Kiet Suc 5 luot; engine sel 'highhp').

## Sự kiện "Triệu hồi Bảo vật" (baovat.py, 2026-12-15)
- Client: ESL2SummonArtifact (EventConstants.EVENTS_SUMMON_ARTIFACT = 20240107), tab trong EVGSkinRoot cạnh Kiếm sĩ
  (kiemsi.config bật v=1). Proto 1055 info / 1056 chọn bảo vật mong muốn / 1057 triệu hồi x1/x10 (cùng dạng 313-315).
- HTTP: events.EVENTS id 10 loại 20240107, urlNext /ev/baovat/packs/{eventId}/{uid}; mua /ev/baovat/buy/... (Ruby).
- Vé 180 (Vé Quay Bảo Vật Đặc Biệt). Pool: 54 bảo vật VIP đỏ (lucky.red_ids) + 268 trang bị VIP phẩm 7 có dòng
  hero_avatar (set mang tên tướng). Tỉ lệ: mong muốn 15%, bảo vật khác 25%, trang bị VIP 40%, vật phẩm 20%; bảo hiểm 30.

## APK "có sẵn server" (HTMT-online-box.apk, 2026-12-15)
- Gói riêng com.satquydoan.game.htmtsv (sửa tại chỗ chuỗi manifest + tên package trong resources.arsc), cài song song bản cũ.
- Launcher activity đổi tên (cùng độ dài) -> com.gg.dmsbridge.UnityBridgeHtmtBoot (classes2.dex, extends UnityBridgeActivity):
  com.htmt.Py giải nén assets/htmt/srv.zip -> files/htmt (giữ server/state/* khi cập nhật), setenv, System.loadLibrary("htmtpy").
- libhtmtpy.so: ELF ARM64 JNI tự dựng (mkjni.py, keystone) -> Py_BytesMain("-c", exec $HTMT_BOOT) chạy TRONG tiến trình game
  (BlueStacks x86 không exec được ELF ARM riêng, chỉ dịch qua native bridge trong app). Python 3.14.3 android (python.org).
- Metadata trỏ http://127.0.0.1:5000; server đọc HTMT_HOST / HTMT_PUBLIC_URL. Cổng 443 không mở được trên Android (icon sự kiện
  eventInfoHomeScreen có thể không hiện). Zip tự viết (align 4 cho mục stored) + ký APK Signature Scheme v2 (Python).
- Build: scratchpad apkserver/ (mksrvzip.py -> build_box.py).

## Giftcode HTMTMAX (events.py GIFTCODE_PACKS, 2026-12-15)
- Client nhập mã ở Cài đặt (PABPanelSetting): GET m_UrlBase + /events/giftcode/v2/use/userId/{u}/sessionId/{s}/code/{c}
  -> PopupMessage(desc). Trước đây server chưa có đường này (chỉ có /ev/code/... của sự kiện Quà tặng, template 24).
- HTMTMAX dùng lại không giới hạn; mỗi lần gửi 4 thư: Ruby/kim cương/vàng/đá; vé triệu hồi (15,16,101,104-106,180,182,191,
  226,227,13,10,14); Cổ ngữ (đá 60000-60005, rương bản vẽ/cổ ngữ); Khí thuật (1066-1070), Thiên phú (206, 205),
  Diệt quỷ ấn (2000000, rương 231-233), Huyết chú (3000-3004), Quỷ hóa (200019), lò rèn bảo vật (2302), đá thời trang;
  + 4 thư trang bị: toàn bộ 388 món (equip.items, lưu theo số lượng) x10, 100 món/thư.
- APK box: Unity đọc PlayerPrefs '<gói>.v2.playerprefs' -> UnityBridgeHtmtBoot ghi lại game_mode/sdk_unity/key_baseurl_setting/
  key_manual_url cho gói mới; game ghép URL thành '/x?:/path' và '/x?::443/...' -> server.py bỏ ':+số' đầu query.
- HTMTMAX thêm thư "Nâng cấp tướng" (100 tỷ vàng, 50 tỷ đá EXP, 10 triệu đá cường hóa/bụi, rương chọn tướng 5/6/9/10 sao,
  SSR, Kiếm khách siêu việt, mảnh 5 sao) và "Trang phục" (38 vật phẩm skin 1000000-1000037 x10). Lên cấp 1->600 = 29,2 tỷ vàng
  + 14,4 tỷ đá EXP / tướng. Tổng 10 thư.
- HTMTMAX "full tài nguyên": + 7 thư "Kho tài nguyên" = 660 vật phẩm thật của db_item_consumable (bỏ 116 mốc nhiệm vụ/nạp/đếm
  theo tiền tố tên, và 1000-1003 tiền tệ ảo); rương (type 2/3/4) x1000, còn lại x100000. + thư "Mảnh tướng & bảo vật":
  29 loại db_item_manh x10000. Tổng 18 thư mỗi lần nhập.
