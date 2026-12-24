# VUSA – Hội Thở Mặt Trời — ghi chép dịch ngược

APK: `E:\VUSA-HoiThoMatTroi.apk` — sha256 `bab2f356acee0acf7c136ebadc115ac10b5d75159571a05fbc75fd0f783f738a`
Package `com.satquydoan.game.mobile`, v4.0.2 (402), arm64-v8a only.

## Engine
- Unity 2022.3.62 (header của `datapack.unity3d`), IL2CPP, metadata v31 không mã hoá.
- Có xLua (`libxlua.so`, `GGCSCore/LuaEnvManager`, `LuaAssetBundleHelper`) → một phần logic có thể là Lua trong asset bundle (chưa xác nhận).
- Dump C#: `cpp2il_cs/DiffableCs/` (Cpp2IL 2022.1.0-pre-release.21, chỉ có chữ ký hàm, không có thân hàm).

## Giao thức game server (đọc từ dump)
- `NetworkController.SendProtoPackage(int serviceId, object proto)` → `GenAction` → `SendPackage(RequestData)`
  → coroutine `WaitForRequest(url, requestData)` dùng **UnityWebRequest (HTTP)** tới `m_UrlGameServer`.
- `pbdson.RequestData { 1: string session; 2: repeated PbAction actions }`
- `pbdson.ResponseData { 2: repeated PbAction aAction }`
- `pbdson.PbAction { 1: int32 actionId; 2: bytes data }` — `data` là protobuf của message tuỳ service.
- Danh sách mã service: `service_ids.txt` (384 hằng số trong `DataSender.cs`).
  Ví dụ: 100 ENTER_SERVER, 113 REQUEST_CONFIG_DATA, 200 HERO_LIST, 300 CAMPAIGN_STATUS, 304 CAMPAIGN_BATTLE.
- WebSocket (`GGCSCore/Network/SocketManager`, `WebSocketClient`) tồn tại riêng; chưa rõ dùng cho gì (có thể chat/push).
- Host: `htmt.vusagaming.uk:443`, danh sách server: `https://htmt.vusagaming.uk/sub?os=`.

## Trận đánh
- `PbBattleResult` chứa `team1/team2`, `aTurn: List<PbHeroTurn>` → `aAttack: List<PbHeroAttack>` → target + effect.
  ⇒ Server tính toàn bộ trận, client chỉ phát lại (suy luận từ cấu trúc message; chưa xem Lua).
- Hệ quả: bản offline phải tự viết bộ tính trận (chỉ số tướng, kỹ năng, hiệu ứng).

## Lua + bảng dữ liệu (đã giải nén)
- `datapack.unity3d` = UnityFS, 76 node: `resources.assets` (1,34 GB) + scene `level*` + `.resS`.
  Giải bằng `unityfs_extract.py` (LZ4 thuần Python, ~40 s) → `bundle_out/resources.assets`.
- `resources.assets`: SerializedFile v22, không typetree, 923.382 object; 3.651 TextAsset → `textassets/`
  (`_index.tsv` = pathID, tên, kích thước). Script: `dump_textassets.py`.
- **Lua không mã hoá, không bytecode**: 2.134 file `.lua` (đường dẫn gốc dạng `_GLua/<Module>/Scripts/...`,
  nhưng TextAsset chỉ giữ tên file).
- **297 bảng `db_*` dạng JSON**: `db_heroes` (chỉ số gốc: attack/hp/armor/speed scale, skill id),
  `db_hero_skill`, `db_buff`, `db_debuff`, `db_battle_effect`, `db_hero_upgrade`, `db_item_*`, `db_level`…
  Các bản `db_x__<pathID>` là biến thể (có thể theo ngôn ngữ) — chưa so sánh.

## Trận đánh — đã xác nhận phía client chỉ phát lại
- `BattleDataModel.lua:151 importFromPbData` / `:432 readBattleEvent` đọc `pb.aTurn` → `aAttack` từ server.
- `BattleDataModel.lua:39 importFromIdleData`: trận "idle" ngoài màn hình chính chỉ là hình ảnh
  (level=1, star=5 cứng), không tính sát thương.
- Không tìm thấy công thức sát thương trong Lua. `BsTestHeroAttack.lua` là công cụ test dựng
  `BattleEventModel` thủ công — dùng làm mẫu cấu trúc sự kiện được.
- ⇒ Server giả cần tự viết bộ mô phỏng trận dựa trên `db_heroes`, `db_hero_skill`, `db_buff`/`db_debuff`.

## Client có sẵn vs server tự quyết
- Client có: `db_vuotai` (3.000 màn chiến dịch 1-1 → 68-50: quái, level, tỉ lệ rơi đồ `loot_*`, `win_reward`),
  `db_quai` (31.919 quái), `db_tower` (1.401 tầng), `db_summon_rate` (6 pool gacha, mỗi pool cộng ~100%),
  `db_vip`, `db_hero_upgrade`, `db_home_quest`, `db_arena_reward`, `db_summon_limit` (gói), item/equipment.
  `DbManager` (C#) nạp campaign/monster/skill/fusion/relic từ các bảng này (bản JSON hoặc `_bin`).
- Request từ Lua chủ yếu là `CommonVector { aLong, aString }` (tham số nhỏ, ví dụ id + số lượng);
  response cũng là `CommonVector`, nhiều chỗ `aString` chứa JSON (`xjson.decode`, ~540 chỗ).
- Server tự quyết: kết quả trận, mọi lần quay ngẫu nhiên (gacha, rơi đồ, nhiệm vụ quán rượu…), trạng thái tài khoản,
  nội dung cửa hàng/thư/nhiệm vụ ngày/sự kiện (`GAME_CONFIG`=113), mọi thứ nhiều người chơi.
- Lưu ý: mỗi bảng có nhiều biến thể `__<pathID>` với số liệu KHÁC nhau (ví dụ chỉ số Rui 24.9 vs 20.3) —
  chưa biết bản nào đang dùng. Server có thể đẩy bảng mới (`AutoUpdateResource`, `db_file_language_server`).
- `db_active_products` chứa id `com.cuuvi.truyenky.*` → bảng dùng lại từ game khác của cùng studio.

## Chưa làm
- Đọc thân hàm (Ghidra/ISIL) cho `WaitForRequest`, `GenAction`, xử lý session/mã hoá.
- Bắt traffic thật bằng giả lập + mitmproxy khi server còn sống.

## Server offline — khung đã dựng (10/12/2026)
- URL trong metadata: `https://htmt.vusagaming.uk` (host) + `/sub?os=` → đã patch sang `http://192.168.1.115:5000`.
- Đóng gói lại: `offline/repack_apk.py` (giữ nguyên nén/thứ tự entry, bỏ META-INF). KHÔNG cần zipalign (native lib APK gốc vốn lệch căn chỉnh → được giải nén khi cài). Ký `jarsigner` v1.
- Protobuf field (đã xác nhận): RequestData{1:session,2:actions}, ResponseData{2:aAction}, PbAction{1:actionId,2:data}, CommonVector{1:aLong rep int64, 2:aString rep string}.
- Đăng nhập offline: SDK Grep/FB dùng mạng thật (`https://%sdlsdk.%s/v1.0/android/`) → bỏ qua. Lối vào: BoxLogin tab "Gosu" → `ButtonLoginGameIdClick` → `/loginById?id=`. (Cần xác nhận cách mở PanelLoginCheat khi test.)
- Endpoint client dùng: GET `/sub?os=`, GET `/pack5?os=&version=&cp=&location=`, (GET/POST) `/login` `/loginById` `/register` `/funtap/login`, PUT `/` (protobuf game server, URL từ server list trả về).
- Khoá JSON client dùng (từ metadata): servers/serverId/serverName/serverUrl/isNew/status, session/userId/role, notices/notice, latestVersion/latestVersionUrl/forceUpdate/showUpdate.
- File: `offline/` (patch_metadata.py, repack_apk.py, build.ps1, README.md, server/server.py, server/pbwire.py + encoders, out/HTMT-offline.apk đã ký).

### Còn làm (theo lỗi khi test)
- Xác nhận shape `/loginById` và `/sub` + `/pack5` client chấp nhận (sửa theo log).
- Mở được màn Gosu login (PanelLoginCheat) hoặc patch để bỏ SDK.
- Handler ENTER_SERVER(100) trả state tài khoản đầy đủ; rồi 200 HERO_LIST, 300 CAMPAIGN_STATUS, shop, mail, quest...
- Mô phỏng trận đánh (server tính, client phát lại) từ db_heroes/db_hero_skill.
- Gacha/drops theo db_summon_rate/loot_*; shop & sự kiện theo bản x7; bot PvP.

## Server offline — Cửa hàng, Thư, Sự kiện (11/12/2026)
- Công cụ: `offline/re/ildis.py` — disassemble hàm C# trong libil2cpp.so, chú thích chuỗi literal / hàm gọi / metadata
  (dùng `E:\htmt_dump\Dumper\script.json`). `--xref <regex>` liệt kê hàm dùng một chuỗi/metadata.
- Cửa hàng (`offline/server/shop.py`): 128 [shopId] -> LCV v0=[shopId, countdown, *PREVIEW phí làm mới],
  v1..=[shopItemId, lượtCònMua, *PREVIEW giá, -1, *PREVIEW vật phẩm]; 121 [shopId,itemId,n] / 122 [shopId,isFree] -> CV RECEIVED.
  Tab PopupShop: 1 chợ, 2 casino, 3 tế đàn, 4 bang, 5 đấu trường, 10 phong ấn, 13 marineford. Client không có bảng hàng hoá.
- Thư (`mail.py`): 219 -> PbListMail{1: PbMail{1 id,2 title,3 message,4 bonus(PREVIEW int32),5 receive,6 time ms,7 senderId}};
  220 [mailId] -> LCV (gộp aLong -> RECEIVED); 221 [mailId] -> CV.
- Sự kiện (`events.py`) là API HTTP GET/JSON riêng: login trả `apiEventRoot` (= HttpEventLoader.URL_BASE) và
  `apiEventListUrl` (URL đầy đủ, thay {serverId}{userId}{type}). Chi tiết = URL_BASE+urlNext, nhận = URL_BASE+urlAction.
  RequestEvent service 8000 list / 8001 detail / 8002 nhận. Parser theo template trong HttpEventLoader.ParseEventData
  (106 Điểm danh -> ParseCheckinEvent; các template khác: 7 ngày, quỹ trưởng thành, đổi vật phẩm... chưa làm).
- Loại danh sách sự kiện ({type}): PopupGameEvents tab0=1, tab1=3, tab2=2; PanelCheckinEvent=2; PopupSpecialEvent=4;
  Popup7Days=7 (sự kiện "7 ngày" nhiều nhiệm vụ, khác template 6). Bảng template->parser đầy đủ ở đầu `events.py`
  (jump table giải tay tại 0xd21859 / 0xd2186d). Template màn Sự kiện chính nhận: 1-3,6-9,10-14,16,17,24,102,104,106,109,113,114,202,206,302,602.
- Phản hồi nhận thưởng: Điểm danh / Tích lũy: status!=0 -> PopupMessage(desc) rồi tải lại; 7 ngày: status!=0 -> Toast,
  không tải lại; Giftcode: URL = m_UrlBase + useCodeUrl (thay {code} viết hoa, {sessionId}) -> Toast(desc).
  Client không tự hiện bảng thưởng cho sự kiện -> server gửi quà vào Hộp thư.
- Đổi trang bị (template 11, PanelExchangeEquipEvent): list[{id, remain, sumDesc, buttonLabel, urlNext, fromItem, toItem}]
  (fromItem/toItem = chuỗi mảng PREVIEW). Nút đổi = URL_BASE + urlNext thay {userId}{eventId}{sessionId}{selectedItem},
  KHÔNG có {buttonPos} -> id món nằm sẵn trong urlNext. Server dùng làm "Đổi nguyên liệu".
- Quỹ trưởng thành (template 5): nút mua là IAP (PanelGrowthFundEvent.BuyClickCB -> product 'data') -> không làm offline.
- Thư có trường `sync`: khi nhận thư, server gửi kèm TỔNG hiện tại của các vật phẩm đã bị trừ qua API HTTP để client cập nhật.

## Nhiệm vụ (QuestScene) — `offline/server/quests.py`
- 852 QUEST_ALL_STATUS -> CV [giây tới reset ngày, giây tới reset tuần]. 307/850 (ngày/tuần) -> LCV: v0=[điểm, điểm max];
  mốc điểm [trạngThái, điểmCần, *PREVIEW]; vector aLong rỗng ngăn cách; nhiệm vụ [id, trạngThái, đi-tới(DropPositionTypeNew),
  tiếnĐộ, mụcTiêu, *PREVIEW] + aString[0]=tên. 309 (thành tựu) -> LCV chỉ gồm nhiệm vụ.
- 308/851/310 nhận: req [questId] (0 = mở mốc điểm) -> CV RECEIVED, client gọi lại trạng thái. QuestPointStatus 0/1/2.
- Client không có bảng nhiệm vụ ngày -> server tự định nghĩa; tiến độ đếm trong game.dispatch_action (quests.on_action).

## Tháp (TowerNewScene) — `offline/server/tower.py`
- 216 TOWER_STATUS -> LCV v0=[tầng(id db_tower), lượtCòn, lượtMax, đếmNgượcMuaLượt, sốLầnQuét, quétMax, giáQuét];
  v1 bỏ qua; từ v2 = nhật ký (aLong + aString[0] tên). 217 TOWER_BATTLE req [uid tướng 0..5] -> PbListBattleResult
  (battle_type = ModePlay.MODE_TOWER_OBLIVION = 3). 257 mua lượt req [n] -> CV [m_Gem, lượtCòn, đếmNgược].
  290 quét -> CV [sốLầnQuét, max, giá, *RECEIVED]. Tháp 2 (581-586) chưa làm.
- db_tower/db_vuotai: monster_level 0 = ô trống (battle.team_from_monsters bỏ qua).

## Đấu trường — Vương miện pha lê (arena.py)
- ArenaScene 327 ARENA_STATUS: CV [?, đếm ngược Pha lê, trạng thái Thách đấu(1=mở), đếm ngược Thách đấu, trạng thái Vô song, đếm ngược Vô song]. Pha lê cần qua ải 9.
- CrystalCrownScene: bảng nhảy 327..334 @0xd217ce (gốc 0x1f38a38); 340 TOP, 345 NOTIFY_LOG, 279 MODE_PLAY.
- 328 CRYSTAL_STATUS: LCV v0=[chiến lực, hạng, điểm, giá vé, vé/trận] (SetPlayerInfo(rank, power, point, priceTicket)); v1=uid đội phòng thủ (1..7 phần tử; rỗng → client bắt chọn đội phòng thủ) → client gọi 333 nếu hết đối thủ.
- 331 SET_DEFENSE req [uid...] → CV rỗng, client tự gọi lại 328. 332 BUY_TICKET req [n] → CV [giá vé, số vé (vật phẩm 4 “Giấy Thách Đấu”), kim cương].
- 333 SEARCH / 340 TOP: pbdson.PbListUser {1 aUser, 2 name, 3 myRank, 4 myInfo}. ArenaPlayer.ImportFromPbUser đọc: id, name, power(7), level(9), avatar[0]=loại, avatar[1]=id, clanInfo.aString[0]=bang, info.aLong[0]=điểm, **userInfo.aLong[0]=khung (bắt buộc có userInfo)**, team=PbTeamHeroInfo{1 id,2 heroId,3 level,4 star,5 point[],6 skin,7 tier}. Hạng = thứ tự trong danh sách.
- 334 BATTLE req [idĐốiThủ, uid vị trí 0..5] → PbListBattleResult, ModePlay 13 (MODE_CRYSTALCROWN).
- Sau trận client gửi 2013 BATTLE_VERIFY_CRYSTAL_CROWN (BattleEndBaseView); màn thắng/thua chỉ hiện khi nhận được → LCV [CV quà RECEIVED, CV [điểm mình, ±, điểm đối thủ, ±]]. Các chế độ khác: 2001..2044 (GameServices.lua).
- 329 BATTLE_RECORD: LCV, mỗi CV: aString[0]=tên; aLong=[idĐốiThủ, battleId, loại avatar, avatar, cấp, điểm ±, giây trước, thắng, là người đánh, khung (phần tử cuối)].
- Server: 50 đối thủ máy cố định theo người chơi (điểm ~640..2600, cấp = (điểm-1000)/8, hệ số chỉ số 0.5..1.0); 5 vé miễn phí/ngày, 20 KC/vé; thắng +2 Xu chiến trường + 20k vàng, thua +1 xu; thưởng hạng hằng ngày theo db_arena_reward gửi qua thư. Thách đấu (Trial, 336-343) và Vô song (ASL) chưa làm.

## Vòng quay may mắn (lucky.py)
- LuckySpinScene.ProcessKEvent @0x204d1xx, bảng nhảy 319..325 @0xd21fd2; 344 (0x158) trạng thái siêu cấp. Tab thường (type 0) và tab siêu cấp (type 1) cùng màn; SuperLuckySpinScene dùng chung 344/324/325.
- DataSender: LuckyRequestStatus → 319; SuperLuckySpinStatus → 344; LuckyRefresh(type) → 320/324 (không tham số); LuckyRotate(type, numb) → 321/325 aLong=[numb]; LuckyBuyChip(n) → 323 [n].
- 319/344 LCV: v0.aLong=[xu 1 lần, xu 10 lần (NUM_CHIP_TO_SPIN_10), giây đếm ngược, KC làm mới, giá xu (m_PriceChip)], v0.aString=[nhãn nút 1, nhãn nút 10]; v1=PREVIEW **đúng 8 ô** (khác 8 → toast lỗi); v2=8 trạng thái ô; v3.aString (tùy chọn, khi có ≥4 vector)=tỉ lệ từng ô (client thêm '%').
- 321/325 LCV: v0=[ô trúng 0..7, *RECEIVED], v1 (tùy chọn)=RECEIVED khác (dùng để trừ xu). 320/324 → CV [kim cương] (gán GameContext gem). 323 → CV RECEIVED (PopupShowBonusEffect).
- Xu: vật phẩm 10 (thường, icon nút), 13 (siêu cấp). Không có bảng quà trong dữ liệu → server tự đặt: 8 ô bốc ngẫu nhiên có trọng số, tự đổi sau 3 giờ; làm mới 20/100 KC; xu thường 20 KC/xu.

## Nâng sao tướng (fusion.py)

- Mỗi mức sao có key tướng riêng trong db_heroes: 4★/5★/6★ và 10★ là các id khác nhau, cùng `avatar` + `type`. Ví dụ Rui: 92 (5★) → 1 (6★) → 271 (10★). Các mức 7–9★ và 11–14★ giữ nguyên key, chỉ tăng trường `star`.
- **230 HERO_FUSE** (FusingStage.ButtonFuseClick → DataSender.HeroFuse @0x2097108)
  - req aLong = uid của tất cả tướng trong các ô; ô 0 là tướng chính.
  - Trả về CV RECEIVED `[5, uidMới, keyMới]`.
  - PanelFusing.ProcessKEvent @0x1f5e264: client tự xoá tướng nguyên liệu, rồi ParseBonusReceived và chạy animation.
  - Công thức trong db_hero_fusion: `material_hero1` = key tướng chính (luôn bằng `material_hero2`). `material 0` = tướng cùng hệ, cùng sao. Có 86 công thức 5→6★ và 12 công thức 4→5★.
- **206 HERO_AWAKEN** (PanelHeroAwaken.ButtonAwakenClick → DataSender.HeroAwaken @0x2090824)
  - req aLong = `[uid tướng, *uid nguyên liệu]`.
  - Trả về CV RECEIVED (phần trừ Đá cường hoá, item 2).
  - PanelHeroInfo.ProcessKEvent (case 0xce): client xoá nguyên liệu (PanelHeroAwaken, hoặc PanelHeroEnable nếu sao > 9) rồi gọi 207; PopupHeroAwakenResult hiện ra khi sao thay đổi.
  - Nguyên liệu theo `db_awaken_hero.mAwaken[saoHIỆNTẠI]`: key "6" là điều kiện 6→7★, key "14" là 14→15★. Điều kiện 7–10★ cài cứng trong HeroAwakenData..ctor (trùng với json). Điều kiện 11–15★ do HfxUpStarMaterial.lua nạp từ json (mAwaken["10"] dùng cho 11★). Đá = `awakenPromotionStone[saoMới-7]`, gồm 2000/3000/4000/10000/20000/30000/40000/50000/70000.
  - Lên 10★ thì đổi key sang tướng 10★ cùng avatar (DbManager.GetKeyHero10StarFromHero6Star). Tối đa 15★: HeroStars.SetStar kẹp về 15, hiển thị 10★ + icon `e1..e5` (5 sao có cánh). PanelHeroEnable hiện hộp max khi sao > 14. GetMaxLevelByStar(≥15) = 330.
- Màn Đột phá (PanelHeroBreakthrough, 4→5★ và 5→6★ từ màn thông tin tướng) cũng gửi 230: chèn uid tướng vào đầu list nguyên liệu.
- Server chỉ kiểm tra uid hợp lệ, số Đá và giới hạn sao. Khi số nguyên liệu lệch công thức thì server chỉ ghi log, vì client đã kiểm tra slot (HeroMaterialSlot.IsHeroFillInMetTheRequirement).
- Chưa làm: 810/811 ghép SS, 245/246 trả tướng / lùi sao, 248 HERO_QUICK_FUSE (ghép nhanh trong Lua QFS).

## Huyết chú thuật (bloodspell.py)

- Tên trong code là BloodSpell (Lua `_GLua/BloodSpell`). Tên hiển thị `LBL_BLOOD_SPELL_TITLE` = "Huyết chú thuật"; các mục con là Cảnh giới, Cộng hưởng, Chỉ số, Đột phá. Vào từ Làng rèn (FVCellFunction.lua). Client tự chặn khi `m_PlayerLevel < 500` (MSG_BLOOD_SPELL_LEVEL_REQUIRE).
  - Không nhầm với "Quỷ thuật" (`LBL_TITLE_DEMON_ART`, Lua DemonSeal, service 1207–1224) hay Hơi thở (BreathArt, service 1114–1122, 1133–1135).
- Dữ liệu `db_blood_fusion`: 18 cảnh giới, từ Huyết Nguyên (cấp 500) đến Huyết Tổ (cấp 755).
  - `data` là 15 cặp `[chỉ số, giá trị]` theo chỉ số LuaGenPoints: 0 ATK, 1 ARMOR, 2 HP, 3 SPEED; 95, 50, 1104, 58, 52, 98 là chỉ số đặc biệt.
  - `exp[k]` = điểm cần để đột phá kỹ năng k.
  - `upgrade` = điểm cần để lên cảnh giới đó; cảnh giới 1 có giá trị -1.
- Service (BloodSpellRoot.processKEvent). Chỉ 1717 là LCV, còn lại là CV (GameServices.lua):
  - 1720 STATUS → `[idFloor, idSkill 0..15, curPoint, maxPoint, perm/phút, giây tới lần cộng, bonus/phút]`
  - 1723 POINT → `[curPoint, giây tới lần cộng]`. Client gọi lại khi đếm ngược về 0; trả 0 thì client không gọi nữa.
  - 1722 UNLOCK_SKILL / 1721 UNLOCK_FLOOR: client bỏ qua nội dung trả về, chạy hiệu ứng, gọi 1720, rồi gọi 207 cho các tướng cộng hưởng khi đóng màn hình.
  - 1717 STATUS_HERO → LCV `v0=[maxSlot, currentSlot, feeUnlocked]`, `v1=[uid theo ô]`
  - 1718 ADD_HERO, req là uid của các ô đang mở → CV `[uid…]`
  - 1719 UNLOCK_SLOT → CV `[currentSlot, feeUnlocked, *RECEIVED]`
- Phần server tự đặt, vì không có dữ liệu gốc:
  - perm = 1000 + 200×(cảnh giới − 1) điểm/phút.
  - bonus = tổng (sao × cấp ÷ 5) của các tướng cộng hưởng.
  - Điểm dừng tích khi đạt maxPoint.
  - Có 5 ô; mở ô 2–5 tốn 500/1000/2000/3000 KC.
  - Chỉ số ATK/ARMOR/HP/SPEED của các kỹ năng đã mở được cộng cho tướng cộng hưởng trong trận (`battle._apply_bloodspell`). Chỉ số đặc biệt chưa được dùng.

## Quỷ thuật — Diệt quỷ ấn (demonseal.py)

- Làng rèn có ô `DemonArt`, mở `_GLua/DemonSeal`, không có điều kiện cấp. Có 3 tab: Diệt quỷ ấn, Dung ngộ, Triệu hồi. Việc đeo ấn nằm trong màn tướng (DemonSealPanelEquip) và chỉ dành cho tướng ≥ 10★.
- Mỗi ấn là một vật phẩm tiêu hao loại 1, id 2000001… lấy từ `db_info_demon_seal`, gồm 74 ấn. `seal_rank` có 4 mức 1–4: 1 Sơ, 2 Cao, 3 Cực. Số bản sao chính là số vật phẩm đang có. Sao ấn chạy từ -1 (chưa kích hoạt) đến 5.
- `db_demon_seal_star_up` gồm các cột rank, to_star, copy_required, food_rank{1,2}_required, plus_warehouse (cấp kho), limit_hero (-1 = vô hạn).
- `db_point_attribute` gồm 500 mốc kho, mỗi mốc có `landmark` và `point_landmark`.
- `db_up_star_awakening` gồm 60 cấp Dung ngộ: food_rank1..3 dùng ấn đã 5★, kèm buff_point.
- Request và response của từng service đã ghi ở docstring của `demonseal.py`. Các service trả LCV là 1207, 1210, 1214, 1220, 1222; còn lại trả CV.
  - Danh sách nguyên liệu gửi theo dạng `[(id, sl)*, -1]` cho từng phẩm chất, bắt đầu từ phẩm chất 1. Client dừng ở nhóm đầu tiên không có yêu cầu.
- Tab Triệu hồi chỉ hiện khi danh sách sự kiện loại 20250730 (EVENTS_SUMMON_DEMON_SEAL) có sự kiện đang chạy. `events.py` có thêm sự kiện id 6 cho việc này.
- Phần server tự đặt, vì không có dữ liệu gốc:
  - Mỗi lần quay tốn 1 Phù Thức Tỉnh (2000000). Vật phẩm này bán cố định trong Chợ: 300 KC, 10 lần mỗi lượt làm mới.
  - Tỉ lệ: ấn ước 2%, Cực 8%, Cao 30%, Sơ 60%. Bảo hiểm 50 lần. Mỗi ấn ước nhận tối đa 5 lần.
  - Mỗi tướng có 6 ô ấn. Ô Dung ngộ mở theo cấp ÷ 10, đúng như client làm.
  - Mỗi ấn chỉ được đeo bởi tối đa `limit_hero` tướng, tính chung cả hai loại ô.
- Chỉ số "Tất cả tướng tăng" từ mốc kho đã kích hoạt và từ Dung ngộ được cộng vào trận, chỉ với loại 0–3 (`battle._apply_demonseal`). Kỹ năng bị động của ấn (`skill_passive`) và các chỉ số %/đặc biệt chưa được mô phỏng.
- Chưa rõ số ô thật trên prefab. Client lặp theo số ô server gửi: gửi nhiều hơn số nút trên prefab có thể gây lỗi Lua, gửi ít hơn thì các ô còn lại hiện khoá. Nếu lỗi, giảm `HANDBOOK_SLOTS` / `AWAKEN_SLOTS`.

## Quỷ Họa Ấn (germa.py)

- Mở bằng nút riêng trong màn thông tin tướng (HfxAddButtonPanelHeroInfo, `_GLua/Germa`).
  - Tướng phải ≥ 10★ và có heroKey trong `UpgradeVoidSkillData` (55 tướng; bản 26 tướng là bản cũ).
- Bảng `UpgradeVoid`: void1..15, bỏ qua 4/8/12/16 → 12 void, mỗi void 30 cấp. Mỗi cấp gồm:
  - `beli`: vàng.
  - `stoneExp`: Đá EXP (item 1).
  - `cost`: Huyết Quỷ (200019).
  - `buff`: [chỉ số, tổng giá trị]. Chỉ số 0 = công, 2 = máu, 3 = tốc.
- Kỹ năng k cần `costHero[k]` tướng 10★ bất kỳ và `costItem[k]`:
  - k = 1: 100k Huyết Quỷ.
  - k = 2..4: Huyết tinh 90/91/92.
- Các service (đều trả CV):
  - 750 trả 16 số `[v1,v2,v3,s1, v4..v6,s2, v7..v9,s3, v10..v12,s4]`.
    - Void: -1 = khoá; giá trị khác = cấp hiện tại.
    - Kỹ năng: -1 = khoá, 0 = mở được, 1 = đã mở.
  - 751 `[uid, voidIdx0]` → `[cấpMới, *RECEIVED]`.
  - 752 `[uid, skillIdx0, *uidNL]` → `[1, *RECEIVED]`. Client tự xoá tướng nguyên liệu.
  - 753 `[uid]` → RECEIVED. Client có hộp xác nhận 100 KC.
- Luật mở khoá, lấy từ chuỗi MGA_LBL_BLOCK_*:
  - Nhóm void 1 mở sẵn.
  - Kỹ năng k mở được khi 3 void của nhóm k đã max và tướng đạt 10+k sao.
  - Kỹ năng k đã mở thì nhóm void k+1 mở.
- Phần tự đặt:
  - Cài lại tốn 100 KC và hoàn lại vàng / Đá EXP / Huyết Quỷ / Huyết tinh. Tướng nguyên liệu không được hoàn.
  - Chợ bán cố định các món sau:

    | Món | Số lượng | Giá |
    |---|---|---|
    | Huyết Quỷ | 10k | 100 KC |
    | Đá EXP | 10 triệu | 100 KC |
    | Vàng | 100 triệu | 100 KC |
    | Huyết tinh 90 / 91 / 92 | — | 200 / 300 / 500 KC |

  - Chợ giờ có 7 món cố định + 8 món ngẫu nhiên = 15 món.
- `conditionVoid8/12/16` = [18,6]/[19,6]/[20,6]: chưa rõ ý nghĩa, đang bỏ qua.
- Chỉ số các void được cộng vào trận (`battle._apply_germa`). Kỹ năng bị động Quỷ Họa chưa mô phỏng.

## Kỹ năng sao cánh — ESkill (eskill.py)

- Phía client: PopupHeroESkill / PanelHeroESkill (C#).
- `db_e_skill`: mỗi sao cánh 11★..15★ có 3 nội tại (`hero_level` = sao, `order` = thứ tự trong nhóm).
  - JSON có dấu ngoặc kép chưa escape trong `new_name`/`desc`, nên `gd.table` đọc ra rỗng → phải tách bằng regex.
- Request 243 HERO_PICK_ESKILL `[heroUid, nhóm (0 = 11★), thứ tự 0..2]` (DataSender.HeroPickESkill).
  - Client bỏ qua nội dung response: ProcessKEvent 0xf3 chỉ gọi SetSkillActive, sau đó HeroRequestInfo (207).
- Trạng thái nằm trong `PbHero.skills` (field 12) = `[thứ tự nhóm 0, nhóm 1, ...]`, -1 nếu nhóm đó chưa chọn.
  - HeroModel.ImportFromPbHero @0x20759d8: nếu sao ≥ 11 thì `m_ListIndexESkillActive.AddRange(pb.skills)`.
  - LoadSkillData: phần tử thứ g là skill đang bật của nhóm g (âm = chưa chọn).
- Skill lv4 trong màn tướng không phải ESkill. Đó là kỹ năng Quỷ Họa Ấn (HfxGermaSkillOfHero đặt m_SkillLevel = 4).
- Tính vào trận (`battle._apply_eskill`):
  - id 1/14: +12% / +20% máu.
  - id 2/13: +10% / +20% công.
  - id 3/12: +30 / +100 tốc.
  - Các nội tại khác (giảm sát thương, hồi máu, nộ…) chưa mô phỏng.

## Thiên Phú — HolyBlessing (talent.py) + giới hạn cấp tướng

- Nút `ButtonHolyBlessing` trong màn thông tin tướng (HfxAddButtonPanelHeroInfo CONFIG_BUTTON[3]); Lua `HLB*.lua`.
- `db_talent_upgrade` có 50 dòng; dòng L là trạng thái ở cấp Thiên Phú L:
  - `material_level_up`: chi phí lên cấp L+1, trả bằng Cổ Thạch 206.
  - `point_level_data`: tổng chỉ số ở cấp L.
  - `skill_unlock_hero_star`: sao Thiên Phú phải có trước khi lên tiếp.
  - `material_star_up` + `copy_hero_star`: chi phí thức tỉnh = Cổ Thạch + Huyết Ngọc 205 + bản sao 5★ cùng avatar (GetKeyHero5StarFromHero10Star).
  - `add_level_star`: phần cộng thêm vào giới hạn cấp tướng.
  - Tổng mỗi tướng: 544.500 Cổ Thạch, 31 Huyết Ngọc, 15 bản sao; giới hạn cấp +270 → 600, khớp 600 dòng `db_hero_upgrade`.
- `db_talent_table` là JSON dict: 3 bảng × 5 ô × 3 skill id (2100xx), feeChangeTable 500, feeReset 1000.
- Các service:
  - 1900 (LCV): rỗng = chưa mở; `v0 = [uid, cấp, saoTP, levelCap, phíĐổiBảng, phíCàiLại, bảng, s1..s5]`. Skill lưu theo id thật.
  - 1901: `[cấp mới, *RECEIVED]`.
  - 1902 `[uid, *uidNL]`: `[x, *RECEIVED]`.
  - 1903: client đọc RECEIVED từ vị trí 7, nên trả 7 số đầu của status rồi đến RECEIVED.
  - 1904: 5 skill id.
  - 1905: RECEIVED.
- Tự đặt: Thiên Phú mở khi tướng 15★; `levelCap` gửi 50.
- Sửa lỗi cũ trong `econ.hero_level_cap`:
  - Bậc chỉ chặn cấp tới 140 (GetMaxLevelByTier, bảng 0xd22260 = 30..140).
  - Ở bậc 6, client dùng `m_MaxLevel` từ server (HfxPopupHeroUpMax: phí bậc chỉ tính cho cấp ≤ 100).
  - Trước đây tướng ≥ 7★ bị kẹt ở cấp 140. Nay ở bậc 6 giới hạn = sao + Thiên Phú (`econ.hero_max_level`, cũng là `PbHero.maxLevel`).

## Trang bị (equip.py)

- Request:
  - 201 `[uid, mã đồ]`.
  - 203 `[uid]`.
  - 208 `[uid, ô]`: ô 0 = tháo hết (PanelHeroEquipment.ButtonUnequipClick); ô 1..4 = vũ khí/giáp/giày/phụ kiện (PopupHeroEquipmentInfo: ô = 5 − EquipmentType).
- Response 201/202/203/208: PanelHeroInfo.ProcessKEvent (jump table 0xd218fa) chỉ phát âm thanh rồi gọi HeroRequestInfo (207). Nội dung response bị bỏ qua.
- `PbHero.aItem` phải có đúng 6 số, theo thứ tự `[m_WeaponKey, m_ArmorKey, m_ShoesKey, m_AccessoryKey, m_ArtifactKey, m_ArtifactStar]` (ImportFromPbHero).
- Kho đồ:
  - Server gửi TỔNG số đồ, tính cả đồ đang mặc (250).
  - Client tự tính số đồ đang dùng từ aItem của các tướng (PlayerInventory.UpdateNumberItemUsed → ItemEquipment.m_NumberUsed; GetNumberUnused = tổng − dùng).
  - Vì vậy tướng bị tiêu (ghép/nguyên liệu) thì đồ của nó tự được trả về kho.
- `db_item_equipment`:
  - type 0..3 = vũ khí/giáp/giày/phụ kiện (EquipmentType = 4 − type).
  - Rèn: `forge_material × material_number` + `forge_cost` vàng; có 64 công thức.
  - `point_desc = [{clazz, faction, hero_avatar?, point}]`. clazz: 1 mage, 2 warrior, 3 priest, 4 ranger, 5 assassin (đối chiếu theo số lượng). `hero_avatar` khớp `db_heroes.avatar`.
- Rèn và bán:
  - 252 ItemForge `[mã ra, n]` → RECEIVED (ForgeScene).
  - 278 rèn nhanh: request là LCV, mỗi vector `[mã ra, n]` → CV RECEIVED (QFGPanelMain). `game.LAST_RAW` giữ byte gốc của request.
  - 256 bán `[mã, n]` → RECEIVED.
- `game.merge_received` đã hỗ trợ loại 6 `[6, id, tổng, thêm]`.
- Trận đấu: cộng chỉ số 0..3 của các dòng áp dụng. Chỉ số đặc biệt (xuyên miễn chống, giảm ST…) chưa mô phỏng.

### Nguồn trang bị
- `db_item_equipment.drop_position` giống nhau ở mọi món (`[5,13,15]`), nên không dùng được.
- Treo máy (302) và nhận nhanh (352) có rơi đồ theo `db_vuotai.loot_item2` của màn đang treo (`{"id": mã đồ, "rate": %}`).
  - Client chỉ dùng cột này để hiện danh sách "có thể rơi". Cách diễn giải tự đặt (`econ.afk_equip_entries`): cứ mỗi 5 phút treo, mỗi món có rate% cơ hội rơi 1 cái.
  - Màn cao rơi đồ tới id 15/36/57/78 (phẩm chất 5).
- Thắng màn Vượt ải: `win_reward` vốn đã cho 1 món đồ (vd `[6,7,1]`).
- Chợ (shop 1):
  - Mỗi lượt làm mới có 3 món phẩm chất 6–7, 6 sao, giá 300 KC/món, mỗi món mua 1 lần. Ưu tiên 2 món riêng cho tướng bạn đang có (`point_desc.hero_avatar`).
  - Số ô vẫn là 17: 9 cố định + 3 đồ cao + 5 ngẫu nhiên.

## Hơi thở thuật (breath.py) — 1114–1128, cửa hàng 20
- Theo db_breath_arts_summon: triệu hồi bằng mảnh, nâng cấp bằng Tinh khí 1066/1067/1068, nâng sao, triển khai tối đa 6, phân giải ra Khí hồn 1069.
- Tự đặt ra (không có trong dữ liệu): vòng quay 8 ô và phần thưởng của nó; mỗi thuật đã triển khai cộng 10% chỉ số của nó cho cả đội.

## Hơi thở nguyên thủy (origin.py) — 1040–1044
- Game không có bảng dữ liệu cho tính năng này nên luật đều do mình tự đặt:
  - Exp = Σ(sao²·10 + cấp) của các tướng; cấp tối đa 30.
  - Kỹ năng mượn tạm các ID kỹ năng có sẵn.
  - Mỗi cấp cộng % công/máu.

## Bùa / Ấn chú (gem.py) — 900–907, 1724–1726
- Có 30 bộ (db_set_name). Triệu hồi tốn Đá thô 60000, Bụi 3 và Đá cường hóa 2, cộng thêm đá phẩm chất, thẻ hệ hoặc bản vẽ nếu chọn.
- Tự đặt ra: chỉ số gốc ngẫu nhiên và % thưởng khi đủ bộ.

## Thần khí / Bảo vật (artifact.py) — 253, 202, 255, 259, 1734–1741
- 253 trả về bộ ba [mã, sao, số lượng tổng]; client tự tính số đang đeo qua aItem[4]/[5]. 208 [uid, 5] = tháo bảo vật.
- Thưởng loại 7: RECEIVED = [7, mã, sao, tổng, thêm], PREVIEW = [7, mã, sao, số].
- Nâng sao: cần upgrade_cost theo phẩm (db_divine_upgrade_data). Điểm nguyên liệu: bảo vật = baseValue + upgradeCost·(sao−1); vật phẩm = 10.
- Lò rèn: phân giải ra Xích Hồng Thiết Sa 2302 (tối đa 60000/tháng). Chế thần khí 10xxx sao 7–12 theo upgradeArtifacts; có đảo ngược và hoàn sao.
- Chỉ số lấy từ effect1..12: mã điểm 0–3 cộng thẳng, 100–102 là ‰ công/thủ/máu; lọc theo hệ và phái.
- Chợ có thêm 2 bảo vật phẩm 6 giá 500 kim cương. Sự kiện triệu hồi bảo vật (ESL2, qua HTTP sự kiện) chưa làm.

## Đá tướng (hstone.py) — 231/232/235/236/238
- PbHero.treasure (trường 9) → HeroModel.m_StoneId (ImportFromPbHero: [pb+0x40] → [hero+0x9c]). Mở khi tướng đạt cấp 40.
- Phản hồi (PopupUpgradeHeroStone.ProcessKEvent, bảng nhảy 232..238):
  - 232 → [đáMới, RECEIVED]
  - 235 → [đá, RECEIVED], hiện nút Lưu
  - 236 → aString [hiệu ứng hiện tại, hiệu ứng chờ lưu] dạng JSON (HeroStoneModel.parseDesc)
  - 238 → lưu thuộc tính đã đổi
- Tự đặt ra: mỗi effectK là một danh sách lựa chọn, mỗi nhóm random một lựa chọn; khóa thuộc tính tốn gem_retain_effect kim cương; nâng đá từ 6 sao trở lên cần thêm Đá nguyên tố theo phái (convert_upgrade_epic).

## Sự cố "Mã lỗi: 750" khi có nhiều tướng (đã sửa)
- Hotfix HfxGermaSkillOfHero.lua của game cứ mỗi lần cuộn danh sách lại gắn thêm onClick cho các ô tướng, và mỗi lần bấm lại gắn thêm cho nút tab/next/prev. Có 259 tướng thì một cú bấm gửi hàng trăm request 750 (UPGRADE_VOID_STATUS).
- ThreadingHTTPServer xử lý song song: một luồng đọc file save đúng lúc luồng khác đang ghi, nên JSONDecodeError → client báo lỗi.
- Đã sửa:
  - Khóa toàn cục: request được xử lý tuần tự (server.py `_LOCK`).
  - Ghi save nguyên tử (ghi file tạm rồi os.replace).
  - Hàng đợi kết nối 1024.
  - Không ghi file cho 32 dịch vụ chỉ đọc đã kiểm chứng (game.READ_ONLY).
- Kết quả: 500 request 750 đồng thời chạy trong 4 giây, 0 lỗi.
- **Nguyên nhân gốc (tìm được qua `HD-Adb logcat`):** `PanelHeroInfo.CheckForPointChange(hm, pbHeroNew)` đọc `pbHero.point[0..13]` mà không kiểm tra độ dài. Server gửi `point` rỗng → ArgumentOutOfRangeException trong ProcessKEvent(207) → NetworkController không bỏ gói, xử lý lại mỗi khung hình → hotfix Lua gửi 750 với tốc độ 60 lần/giây, và nút Tăng Level bị kẹt.
  - Sửa: PbHero.point = 19 giá trị đầu của `db_hero.point` (pbwire._db_points).
    - Client hiển thị chỉ số bằng chính mảng cố định này (DbManager.GetHeroModel), không tính theo cấp.
    - CheckForPointChange: chênh = (int)point[i] − chỉ số hiện tại; AddPointChangeToList chỉ bỏ qua khi chênh == 0. Gửi số 0 sẽ hiện "Công -47065…", gửi đúng mảng db thì chênh = 0 và không có popup.
    - HeroModel.ImportFromPbHero chỉ ghi đè chỉ số khi Count ≥ 20. Map: 0→0xd8 công, 1→0xe8 thủ, 2→0xe0 máu, 3→0xf0 tốc độ, 5..13→0x110..0x130 (11 miễn chống ‰, 12 giảm sát thương ‰), 16→0x158, 18→0x168, 30..32→0x20..0x28, 95/100/104→0x138/0x13c/0x134.
    - Chưa làm: gửi đủ ≥ 20 phần tử để chỉ số hiển thị tăng theo cấp (cần biết hết ý nghĩa các vị trí 16/18/30–32/95–104).
- Tăng level kẹt ở cấp 38 không phải lỗi: cấp 39 cần 3600 Linh hồn (item 1) mà save chỉ có 448; Level Max (471) cần 31.056.
  - Đọc log client: `"/c/Program Files/BlueStacks_nxt/HD-Adb.exe" -s emulator-5554 logcat -d | grep Unity`.
