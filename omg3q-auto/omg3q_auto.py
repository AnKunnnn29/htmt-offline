"""OMG3Q - tu dong vuot ai (普通副本) + nhan ruong tren BlueStacks qua ADB.

Cach chay:
    python omg3q_auto.py                 # chay den khi Ctrl+C / thua / ket
    python omg3q_auto.py --max 20        # dung sau 20 tran thang
    python omg3q_auto.py --no-chest      # khong nhan ruong
    python omg3q_auto.py --shot          # chup man hinh hien tai -> debug/shot.png
    python omg3q_auto.py --grab ten x1 y1 x2 y2   # cat anh mau -> templates/ten.png

Tool chi nhin man hinh va bam, khong sua game.
"""
import argparse
import glob
import os
import subprocess
import sys
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TPL_DIR = os.path.join(HERE, "templates")
DEBUG_DIR = os.path.join(HERE, "debug")
ADB_CANDIDATES = [
    r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe",
    r"C:\Program Files\BlueStacks\HD-Adb.exe",
    "adb",
]
W, H = 1600, 900  # do phan giai anh mau duoc cat


def log(msg):
    print(time.strftime("[%H:%M:%S] ") + msg, flush=True)


class Device:
    def __init__(self, serial):
        self.adb = next((p for p in ADB_CANDIDATES if p == "adb" or os.path.exists(p)), "adb")
        self.serial = serial
        if not self.serial:
            out = subprocess.run([self.adb, "devices"], capture_output=True, text=True).stdout
            devs = [l.split()[0] for l in out.splitlines()[1:] if l.strip().endswith("device")]
            if not devs:
                sys.exit("Khong thay BlueStacks qua ADB. Bat ADB trong Settings > Advanced cua BlueStacks.")
            self.serial = devs[0]
        log(f"Ket noi {self.serial}")

    def _run(self, *args, **kw):
        return subprocess.run([self.adb, "-s", self.serial, *args], capture_output=True, **kw)

    def screen(self):
        data = self._run("exec-out", "screencap", "-p").stdout
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise RuntimeError("Chup man hinh that bai")
        if img.shape[1] != W or img.shape[0] != H:
            img = cv2.resize(img, (W, H))
        return img

    def tap(self, x, y):
        sx, sy = self.size
        self._run("shell", "input", "tap", str(int(x * sx / W)), str(int(y * sy / H)))

    def swipe(self, x1, y1, x2, y2, ms=500):
        sx, sy = self.size
        self._run("shell", "input", "swipe", *(str(int(v)) for v in (
            x1 * sx / W, y1 * sy / H, x2 * sx / W, y2 * sy / H, ms)))

    @property
    def size(self):
        if not hasattr(self, "_size"):
            out = self._run("shell", "wm", "size", text=True).stdout
            wh = out.strip().split()[-1].split("x")
            w, h = int(wh[0]), int(wh[1])
            self._size = (max(w, h), min(w, h))  # man hinh ngang
        return self._size


def load_templates():
    tpls = {}
    for path in glob.glob(os.path.join(TPL_DIR, "*.png")):
        name = os.path.splitext(os.path.basename(path))[0]
        group = name.rstrip("0123456789_")  # swords, swords2 -> swords
        img = cv2.imread(path, cv2.IMREAD_COLOR)
        if img is not None:
            tpls.setdefault(group, []).append(img)
    return tpls


def find(screen, tpls, group, thresh=0.8):
    """Tra ve (x, y, score) tam cua anh mau khop nhat, hoac None."""
    best = None
    for t in tpls.get(group, []):
        if t.shape[0] > screen.shape[0] or t.shape[1] > screen.shape[1]:
            continue
        res = cv2.matchTemplate(screen, t, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(res)
        if score >= thresh and (best is None or score > best[2]):
            best = (loc[0] + t.shape[1] // 2, loc[1] + t.shape[0] // 2, score)
    return best


def find_all(screen, tpls, group, thresh=0.8):
    """Tat ca vi tri khop (tam), da loai cac diem trung nhau."""
    pts = []
    for t in tpls.get(group, []):
        res = cv2.matchTemplate(screen, t, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(res >= thresh)
        for x, y in sorted(zip(xs, ys), key=lambda p: -res[p[1], p[0]]):
            cx, cy = x + t.shape[1] // 2, y + t.shape[0] // 2
            if all(abs(cx - px) > 40 or abs(cy - py) > 40 for px, py in pts):
                pts.append((int(cx), int(cy)))
    return pts


def is_orange(screen, x, y):
    """Nut 领取 mau cam (nhan duoc) hay xam (chua du dieu kien)."""
    hsv = cv2.cvtColor(screen[y - 15:y + 15, x - 90:x + 90], cv2.COLOR_BGR2HSV)
    return hsv[..., 1].mean() > 130


class Bot:
    # Bam xuong duoi bieu tuong 2 thanh kiem (ban do chuong / ban do the gioi).
    # Thu lan luot cac do lech neu bam lan dau khong an.
    SWORD_OFFSETS = [250, 150, 330]
    # 3 ruong sao (10/20/30) o thanh duoi ban do chuong
    STAR_CHESTS = [(185, 815), (365, 815), (545, 815)]
    CLOSE_REWARD = (800, 120)  # bam ngoai bang 副本奖励 de dong

    def __init__(self, dev, max_wins, idle_limit, chests=True):
        self.dev = dev
        self.tpls = load_templates()
        self.max_wins = max_wins
        self.idle_limit = idle_limit
        self.chests = chests and all(
            g in self.tpls for g in ("claim", "map_chest", "star_chest_empty", "chapter_map", "world_map"))
        if chests and not self.chests:
            log("Thieu anh mau ruong -> tat chuc nang nhan ruong")
        self.claimed = 0
        self.pending_chest = None  # (key, thoi diem bam)
        self.not_ready = {}  # key ruong -> so tran thang luc thay chua du dieu kien
        self.visiting_old = False  # dang ghe chuong cu de nhan ruong
        self.marker_visit_wins = -1
        self.back_taps = 0  # so lan vuot ban do the gioi
        self.chapter_backs = 0  # so lan bam quay lai tu ban do chuong
        self.wins = 0
        self.in_battle = False  # da thay nut 跳过 ma chua thay 战斗胜利
        self.won_this_battle = False
        self.last_action = time.time()
        self.sword_tries = 0
        self.challenge_tries = 0
        self.last_sword = None
        missing = [g for g in ("skip_story", "skip_battle", "victory", "tap_close", "swords",
                               "challenge", "stage_dialog") if g not in self.tpls]
        if missing:
            sys.exit(f"Thieu anh mau trong templates/: {missing}")

    def acted(self):
        self.last_action = time.time()

    def count_win(self, note=""):
        self.wins += 1
        self.back_taps = 0
        self.chapter_backs = 0
        log(f"THANG tran thu {self.wins}{note}")

    def save_debug(self, screen, tag):
        os.makedirs(DEBUG_DIR, exist_ok=True)
        path = os.path.join(DEBUG_DIR, f"{time.strftime('%H%M%S')}_{tag}.png")
        cv2.imwrite(path, screen)
        return path

    # ---------------- ruong ----------------
    def next_chest(self, s):
        """Ruong tiep theo nen bam tren ban do chuong, hoac None."""
        for i, (x, y) in enumerate(self.STAR_CHESTS):
            key = ("star", i)
            region = s[y - 45:y + 45, x - 65:x + 65]
            if find(region, self.tpls, "star_chest_empty", 0.8):
                continue  # da nhan
            if key in self.not_ready and self.wins - self.not_ready[key] < 2:
                continue
            return key, (x, y)
        for x, y in find_all(s[:760], self.tpls, "map_chest", 0.8):
            key = ("map", round(x / 60), round(y / 60))
            if key in self.not_ready and self.not_ready[key] >= self.wins:
                continue
            return key, (x, y)
        return None

    def handle_chests(self, s):
        """Tra ve True neu da thao tac (bam) lien quan den ruong."""
        if self.pending_chest:
            key, since = self.pending_chest
            hit = find(s, self.tpls, "claim", 0.75)
            if hit:
                self.pending_chest = None
                if is_orange(s, hit[0], hit[1]):
                    self.claimed += 1
                    log(f"Nhan ruong {key[0]} (tong {self.claimed})")
                    self.dev.tap(hit[0], hit[1])
                else:
                    log(f"Ruong {key[0]} chua du dieu kien")
                    self.not_ready[key] = self.wins
                    self.dev.tap(*self.CLOSE_REWARD)
                self.acted()
                time.sleep(1.5)
                return True
            if find(s, self.tpls, "stage_dialog", 0.85):
                # bam ruong trung nhan vat -> mo nham bang ai, dong lai, khong danh
                self.pending_chest = None
                self.not_ready[key] = self.wins
                self.dev.tap(150, 450)
                self.acted()
                time.sleep(1.2)
                return True
            if time.time() - since > 4:
                log(f"Bam ruong {key} khong mo bang nao")
                self.pending_chest = None
                self.not_ready[key] = self.wins
            return False

        if find(s, self.tpls, "chapter_map", 0.8):
            target = self.next_chest(s)
            if target:
                key, (x, y) = target
                log(f"Thu mo ruong {key[0]} o ({x},{y})")
                self.pending_chest = (key, time.time())
                self.dev.tap(x, y)
                self.acted()
                time.sleep(1.5)
                return True
            if self.visiting_old:
                log("Da nhan het ruong chuong cu -> quay lai ban do the gioi")
                self.visiting_old = False
                self.dev.tap(60, 40)
                self.acted()
                time.sleep(2.0)
                return True
            return False

        if find(s, self.tpls, "world_map", 0.8):
            mk = find(s, self.tpls, "has_chest", 0.8)
            if mk and self.marker_visit_wins != self.wins:
                log("Chuong cu con ruong (有宝箱) -> vao nhan")
                self.marker_visit_wins = self.wins
                self.visiting_old = True
                self.not_ready.clear()
                self.dev.tap(mk[0] - 100, mk[1] + 145)
                self.acted()
                time.sleep(2.5)
                return True
        return False

    # ---------------- vong chinh ----------------
    def step(self):
        s = self.dev.screen()

        hit = find(s, self.tpls, "victory", 0.75)
        if hit:
            if not self.won_this_battle:
                self.count_win()
            self.won_this_battle = True
            self.in_battle = False
            self.dev.tap(1250, 650)  # bam vung trong de dong bang ket qua
            self.acted()
            time.sleep(1.5)
            return

        hit = find(s, self.tpls, "skip_story")
        if hit:
            log("Bo qua hoi thoai")
            self.dev.tap(hit[0], hit[1])
            self.acted()
            time.sleep(1.2)
            return

        hit = find(s, self.tpls, "skip_battle")
        if hit and self.won_this_battle:
            # Nut 跳过 mo con nam sau bang thang -> khong phai tran moi
            self.dev.tap(1250, 650)
            self.acted()
            time.sleep(1.0)
            return
        if hit:
            if not self.in_battle:
                log("Vao tran -> bo qua tran")
            self.in_battle = True
            self.sword_tries = 0
            self.challenge_tries = 0
            self.dev.tap(hit[0], hit[1])
            self.acted()
            time.sleep(1.0)
            return

        hit = find(s, self.tpls, "defeat", 0.75)
        if hit:
            path = self.save_debug(s, "thua")
            raise StopIteration(f"THUA tran (anh: {path}). Nang luc chien roi chay lai.")

        hit = find(s, self.tpls, "got_it", 0.85)
        if hit:
            log("Dong bang mo tinh nang moi (知道了)")
            self.dev.tap(hit[0], hit[1])
            self.acted()
            time.sleep(1.2)
            return

        if self.chests and self.pending_chest and self.handle_chests(s):
            return

        # Bang 提示 "战力碾压" (luc chien vuot xa ai): chon 挑战 (danh binh thuong)
        hit = find(s, self.tpls, "hint_challenge", 0.85)
        if hit and find(s, self.tpls, "hint_title", 0.85):
            log("Bang 提示 -> chon 挑战")
            self.dev.tap(hit[0], hit[1])
            self.acted()
            time.sleep(2.0)
            return

        hit = find(s, self.tpls, "challenge", 0.85)
        # Chi bam 挑战 khi bang thong tin ai hien day du (khong co bang khac de len,
        # vi du bang mua the luc) -> khong bao gio bam nham nut mua.
        if hit and find(s, self.tpls, "stage_dialog", 0.85):
            self.challenge_tries += 1
            if self.challenge_tries > 5:
                path = self.save_debug(s, "het_the_luc")
                raise StopIteration(f"Bam 挑战 5 lan khong vao tran -> co the HET THE LUC (anh: {path}).")
            log("Bam 挑战")
            self.dev.tap(hit[0], hit[1])
            self.acted()
            time.sleep(2.0)
            return

        hit = find(s, self.tpls, "tap_close", 0.75)
        if hit:
            if self.challenge_tries:
                log(f"Dong bang thong bao sau 挑战 (anh: {self.save_debug(s, 'sau_challenge')})")
            else:
                log("Dong bang thong bao")
            self.dev.tap(hit[0], hit[1])
            self.acted()
            time.sleep(1.2)
            return

        if self.chests and not self.in_battle and self.handle_chests(s):
            return

        hit = find(s, self.tpls, "swords", 0.7)
        if not hit:
            # Ai cuoi chuong nam sat mep tren: chi thay chuoi kiem
            top = find(s[:150], self.tpls, "swords_top", 0.8)
            if top:
                hit = (top[0], top[1] + 20, top[2])
        if hit:
            if self.in_battle:
                # Ve ban do ma khong kip thay bang thang: neu kiem van o ai cu -> THUA
                self.in_battle = False
                ls = self.last_sword
                if ls and abs(hit[0] - ls[0]) < 40 and abs(hit[1] - ls[1]) < 40:
                    path = self.save_debug(s, "thua")
                    raise StopIteration(f"Kiem van o ai cu sau tran -> co the da THUA (anh: {path}).")
                self.count_win(" (ai da qua)")
            if self.max_wins and self.wins >= self.max_wins:
                raise StopIteration(f"Da du {self.max_wins} tran thang.")
            same = self.last_sword and abs(hit[0] - self.last_sword[0]) < 15 and abs(hit[1] - self.last_sword[1]) < 15
            self.sword_tries = self.sword_tries + 1 if same else 0
            if self.sword_tries >= len(self.SWORD_OFFSETS) * 2:
                path = self.save_debug(s, "ket_kiem")
                raise StopIteration(f"Bam ai tiep theo nhieu lan khong vao duoc (het the luc?) anh: {path}")
            off = self.SWORD_OFFSETS[self.sword_tries % len(self.SWORD_OFFSETS)]
            x, y = hit[0], min(hit[1] + off, H - 120)
            log(f"Mo ai tiep theo (kiem o {hit[0]},{hit[1]}; bam {x},{y})")
            self.last_sword = hit[:2]
            self.won_this_battle = False  # bat dau ai moi
            self.dev.tap(x, y)
            self.acted()
            time.sleep(2.5)
            return

        # Ban do the gioi khong thay kiem -> chuong hien tai nam ngoai man hinh
        if find(s, self.tpls, "world_map", 0.8):
            # Vuot lan luot: trai, phai, phai, phai, trai... (moi lan ~1/3 man hinh)
            pattern = [-1, 1, 1, 1, -1, -1, -1, -1]
            if self.back_taps >= len(pattern):
                path = self.save_debug(s, "ket_the_gioi")
                raise StopIteration(f"Khong tim thay chuong tiep theo (anh: {path}).")
            d = pattern[self.back_taps] * 500
            self.back_taps += 1
            log("Vuot ban do the gioi tim chuong hien tai")
            self.dev.swipe(800 - d / 2, 450, 800 + d / 2, 450)
            self.acted()
            time.sleep(1.5)
            return

        # Ban do chuong da xong het (khong con kiem, khong con ruong) -> ve ban do the gioi
        if find(s, self.tpls, "chapter_map", 0.8) and time.time() - self.last_action > 8:
            self.chapter_backs += 1
            if self.chapter_backs > 5:
                path = self.save_debug(s, "ket_chuong")
                raise StopIteration(f"Khong tim thay ai tiep theo (anh: {path}).")
            log("Chuong da xong -> ve ban do the gioi")
            self.dev.tap(60, 40)
            self.acted()
            time.sleep(2.0)
            return

        if time.time() - self.last_action > self.idle_limit:
            path = self.save_debug(s, "ket")
            raise StopIteration(f"{self.idle_limit}s khong nhan ra man hinh nao (anh: {path}).")
        time.sleep(0.7)

    def run(self):
        log("Bat dau. Ctrl+C de dung.")
        try:
            while True:
                self.step()
        except StopIteration as e:
            log(f"DUNG: {e}")
        except KeyboardInterrupt:
            log("Nguoi dung dung.")
        log(f"Tong so tran thang: {self.wins}, ruong da nhan: {self.claimed}")


def main():
    ap = argparse.ArgumentParser(description="OMG3Q auto vuot ai")
    ap.add_argument("--serial", help="ADB serial, mac dinh lay may dau tien")
    ap.add_argument("--max", type=int, default=0, help="dung sau N tran thang (0 = khong gioi han)")
    ap.add_argument("--idle", type=int, default=40, help="dung neu N giay khong nhan ra man hinh nao")
    ap.add_argument("--no-chest", action="store_true", help="khong nhan ruong")
    ap.add_argument("--shot", action="store_true", help="chup man hinh -> debug/shot.png")
    ap.add_argument("--grab", nargs=5, metavar=("TEN", "X1", "Y1", "X2", "Y2"), help="cat anh mau tu man hinh hien tai")
    a = ap.parse_args()

    dev = Device(a.serial)
    if a.shot or a.grab:
        s = dev.screen()
        if a.shot:
            os.makedirs(DEBUG_DIR, exist_ok=True)
            cv2.imwrite(os.path.join(DEBUG_DIR, "shot.png"), s)
            log("Da luu debug/shot.png (toa do theo khung 1600x900)")
        if a.grab:
            name, x1, y1, x2, y2 = a.grab[0], *map(int, a.grab[1:])
            cv2.imwrite(os.path.join(TPL_DIR, f"{name}.png"), s[y1:y2, x1:x2])
            log(f"Da luu templates/{name}.png")
        return
    Bot(dev, a.max, a.idle, chests=not a.no_chest).run()


if __name__ == "__main__":
    main()
