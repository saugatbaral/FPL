import requests
from PIL import Image, ImageDraw
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
import math, sys, os, re

# Square page: 160mm x 160mm
SIZE = 160 * mm
PAGE = (SIZE, SIZE)

# ── Light palette: green / white / black ─────────────────────────────────────
BG_WHITE       = colors.HexColor("#f8faf8")   # page background
CARD_WHITE     = colors.HexColor("#ffffff")   # card surface
GREEN_DARK     = colors.HexColor("#1a6b2f")   # primary dark green
GREEN_MID      = colors.HexColor("#2e8b4a")   # mid green accents
GREEN_LIGHT    = colors.HexColor("#d4edda")   # very light green fill
GREEN_PALE     = colors.HexColor("#eaf5ed")   # near-white green tint
BLACK          = colors.HexColor("#0d0d0d")
GREY_DARK      = colors.HexColor("#2c2c2c")
GREY_MID       = colors.HexColor("#888888")
GREY_LIGHT     = colors.HexColor("#e0e0e0")
WHITE          = colors.HexColor("#ffffff")

POS_BG = {
    "GK":  (colors.HexColor("#fff3cd"), colors.HexColor("#856404"), colors.HexColor("#ffc107")),
    "DEF": (colors.HexColor("#d4edda"), colors.HexColor("#155724"), colors.HexColor("#28a745")),
    "MID": (colors.HexColor("#d1ecf1"), colors.HexColor("#0c5460"), colors.HexColor("#17a2b8")),
    "FWD": (colors.HexColor("#f8d7da"), colors.HexColor("#721c24"), colors.HexColor("#dc3545")),
}

PAD = 9 * mm   # outer card padding

def get_thumbnail_url(drive_url):
    if not drive_url: return ""
    if "id=" in drive_url:   fid = drive_url.split("id=")[-1].strip()
    elif "/d/" in drive_url: fid = drive_url.split("/d/")[1].split("/")[0]
    else: return drive_url
    return f"https://drive.google.com/thumbnail?id={fid}&sz=w600"

def fetch_image(url):
    if not url: return None
    try:
        r = requests.get(url, timeout=10)
        if "text/html" in r.headers.get("Content-Type", ""): return None
        return Image.open(BytesIO(r.content)).convert("RGB")
    except:
        return None

def square_image_reader(img, size=400):
    """Resize and crop to a perfect square."""
    img = img.convert("RGB")
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top  = (h - side) // 2
    img  = img.crop((left, top, left+side, top+side))
    img  = img.resize((size, size), Image.LANCZOS)
    buf  = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)

def initials(name):
    return "".join(p[0].upper() for p in name.strip().split()[:2])

def draw_football_bg(c, x, y, w, h):
    """Subtle light football pitch lines on white background."""
    c.saveState()
    c.setStrokeColor(GREEN_LIGHT)
    c.setLineWidth(0.8)
    # Outer boundary
    c.roundRect(x, y, w, h, 3, stroke=1, fill=0)
    # Center circle
    cx, cy = x + w/2, y + h/2
    c.circle(cx, cy, min(w,h)*0.18, stroke=1, fill=0)
    c.circle(cx, cy, 2, stroke=0, fill=1)
    # Halfway line (horizontal)
    c.line(x+4, cy, x+w-4, cy)
    # Penalty arcs top and bottom
    c.arc(cx - w*0.16, y + h*0.72, cx + w*0.16, y + h*0.98,
          startAng=200, extent=140)
    c.arc(cx - w*0.16, y + h*0.02, cx + w*0.16, y + h*0.28,
          startAng=20, extent=140)
    c.restoreState()

def draw_card(c, player):
    S = SIZE
    P = PAD

    # Font aliases — Times New Roman via ReportLab built-ins
    TNR        = "Times-Roman"
    TNR_BOLD   = "Times-Bold"
    TNR_ITALIC = "Times-Italic"

    # ── Page background ──────────────────────────────────────────────────────
    c.setFillColor(BG_WHITE)
    c.rect(0, 0, S, S, stroke=0, fill=1)

    # Subtle dot grid
    c.setFillColor(GREEN_LIGHT)
    dot_gap = 8 * mm
    for gx in range(int(dot_gap / 2), int(S), int(dot_gap)):
        for gy in range(int(dot_gap / 2), int(S), int(dot_gap)):
            c.circle(gx, gy, 0.8, stroke=0, fill=1)

    # ── Main card ────────────────────────────────────────────────────────────
    card_x = P
    card_y = P
    card_w = S - 2 * P
    card_h = S - 2 * P
    r = 5

    # Shadow
    c.setFillColor(colors.HexColor("#c8dfc8"))
    c.roundRect(card_x + 3, card_y - 3, card_w, card_h, r, stroke=0, fill=1)
    # White card surface
    c.setFillColor(CARD_WHITE)
    c.setStrokeColor(GREEN_MID)
    c.setLineWidth(1.2)
    c.roundRect(card_x, card_y, card_w, card_h, r, stroke=1, fill=1)

    # ── Green header band (top of card) ──────────────────────────────────────
    header_h = 12 * mm
    header_y = card_y + card_h - header_h

    # Rounded top, flat bottom
    c.setFillColor(GREEN_DARK)
    c.roundRect(card_x, header_y, card_w, header_h, r, stroke=0, fill=1)
    c.rect(card_x, header_y, card_w, header_h / 2, stroke=0, fill=1)

    # League label — Times-Bold, centred in header
    c.setFillColor(WHITE)
    c.setFont(TNR_BOLD, 8)
    c.drawCentredString(
        card_x + card_w / 2,
        header_y + (header_h - 8) / 2,        # vertically centred for 8pt font
        "PU FANTASY PREMIER LEAGUE"
    )

    # ── Position badge ────────────────────────────────────────────────────────
    pos              = player.get("position", "MID")
    pbg, ptxt, pbord = POS_BG.get(pos, POS_BG["MID"])

    badge_fs = 14                              # font size for position text
    badge_h  = 9 * mm
    badge_w  = card_w * 0.36                  # wider so text has room
    badge_cx = card_x + card_w / 2            # horizontal centre of card
    badge_x  = badge_cx - badge_w / 2
    badge_y  = header_y - badge_h - 4 * mm

    # Pill background
    c.setFillColor(pbg)
    c.setStrokeColor(pbord)
    c.setLineWidth(1.5)
    c.roundRect(badge_x, badge_y, badge_w, badge_h, badge_h / 2, stroke=1, fill=1)

    # Position text — perfectly centred inside pill
    c.setFillColor(ptxt)
    c.setFont(TNR_BOLD, badge_fs)
    text_y = badge_y + (badge_h - badge_fs) / 2   # true vertical centre
    c.drawCentredString(badge_cx, text_y, pos)

    # ── Player name ───────────────────────────────────────────────────────────
    name        = player["name"].upper()
    name_area_w = card_w - 8 * mm
    name_fs     = 28                           # start large
    c.setFont(TNR_BOLD, name_fs)
    while c.stringWidth(name, TNR_BOLD, name_fs) > name_area_w and name_fs > 16:
        name_fs -= 0.5
    c.setFont(TNR_BOLD, name_fs)

    name_y = badge_y - name_fs - 3 * mm
    c.setFillColor(BLACK)
    c.drawCentredString(card_x + card_w / 2, name_y, name)

    # Green underline beneath name
    ul_w = c.stringWidth(name, TNR_BOLD, name_fs) + 6 * mm
    ul_x = card_x + card_w / 2 - ul_w / 2
    ul_y = name_y - 2
    c.setStrokeColor(GREEN_MID)
    c.setLineWidth(1.8)
    c.line(ul_x, ul_y, ul_x + ul_w, ul_y)

    # ── Square photo area ─────────────────────────────────────────────────────
    strip_h   = 13 * mm                        # reserve for faculty strip
    img_gap   = 4 * mm
    img_top_y = ul_y - img_gap
    img_bot_y = card_y + strip_h + img_gap
    img_side  = img_top_y - img_bot_y
    img_x     = card_x + (card_w - img_side) / 2
    img_y     = img_bot_y

    # Football pitch bg
    c.setFillColor(GREEN_PALE)
    c.setStrokeColor(GREEN_LIGHT)
    c.setLineWidth(1)
    c.roundRect(img_x, img_y, img_side, img_side, 3, stroke=1, fill=1)
    draw_football_bg(c, img_x + 2, img_y + 2, img_side - 4, img_side - 4)

    # Photo or initials
    pil = fetch_image(player.get("photo", ""))
    if pil:
        rdr = square_image_reader(pil, 500)
        c.drawImage(rdr, img_x, img_y, img_side, img_side,
                    preserveAspectRatio=False, mask="auto")
    else:
        cx2 = img_x + img_side / 2
        cy2 = img_y + img_side / 2
        c.setFillColor(GREEN_LIGHT)
        c.roundRect(img_x, img_y, img_side, img_side, 3, stroke=0, fill=1)
        init_fs = img_side * 0.30
        c.setFillColor(GREEN_MID)
        c.setFont(TNR_BOLD, init_fs)
        c.drawCentredString(cx2, cy2 - init_fs * 0.35, initials(player["name"]))

    # Green border over image
    c.setStrokeColor(GREEN_MID)
    c.setLineWidth(2)
    c.roundRect(img_x, img_y, img_side, img_side, 3, stroke=1, fill=0)

    # ── Bottom strip: faculty ─────────────────────────────────────────────────
    strip_y = card_y

    c.setFillColor(GREEN_PALE)
    c.rect(card_x, strip_y, card_w, strip_h, stroke=0, fill=1)

    # Top border line
    c.setStrokeColor(GREEN_MID)
    c.setLineWidth(0.8)
    c.line(card_x + 3 * mm, strip_y + strip_h,
           card_x + card_w - 3 * mm, strip_y + strip_h)

    # Football icon (solid circle + cross)
    icon_cx = card_x + 6 * mm
    icon_cy = strip_y + strip_h / 2
    icon_r  = 3.5
    c.setFillColor(GREEN_DARK)
    c.circle(icon_cx, icon_cy, icon_r, stroke=0, fill=1)
    c.setStrokeColor(WHITE)
    c.setLineWidth(0.7)
    c.line(icon_cx - icon_r, icon_cy, icon_cx + icon_r, icon_cy)
    c.line(icon_cx, icon_cy - icon_r, icon_cx, icon_cy + icon_r)

    # "FACULTY" micro-label
    label_fs = 6.5
    c.setFillColor(GREEN_MID)
    c.setFont(TNR_BOLD, label_fs)
    c.drawString(card_x + 12 * mm,
                 strip_y + strip_h * 0.60,
                 "FACULTY")

    # Faculty value
    fac = player.get("faculty", "")
    if len(fac) > 35:
        fac = fac[:33] + ".."
    fac_fs = 11
    c.setFillColor(GREY_DARK)
    c.setFont(TNR_BOLD, fac_fs)
    c.drawString(card_x + 12 * mm,
                 strip_y + strip_h * 0.60 - label_fs - 2,
                 fac)

    c.showPage()


def generate_cards(players, out_dir="player_cards_pdf"):
    os.makedirs(out_dir, exist_ok=True)
    for p in players:
        safe = re.sub(r'[^\w]', '_', p["name"])[:40]
        out  = os.path.join(out_dir, f"{safe}.pdf")
        print(f"  → {p['name']} ({p['position']})")
        cv   = canvas.Canvas(out, pagesize=PAGE)
        cv.setTitle(f"Player Card — {p['name']}")
        draw_card(cv, p)
        cv.save()
        print(f"    ✅ {out}")


def load_from_sheets():
    import gspread
    from oauth2client.service_account import ServiceAccountCredentials
    scope = ["https://spreadsheets.google.com/feeds",
             "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
    client = gspread.authorize(creds)
    data = client.open("PU FPL registration form  (Responses)").sheet1.get_all_records()
    fkey = 'Which Faculty & Semester? \n(Write "convocated" if ex student)'
    players = []
    for row in data:
        name = str(row.get("Full_Name:", "")).strip()
        if not name: continue
        players.append({
            "name":     name,
            "position": str(row.get("Preferred_Position", "MID")).strip(),
            "faculty":  str(row.get(fkey, "")).strip(),
            "photo":    get_thumbnail_url(str(row.get("Upload Photo (PP size if possible)", ""))),
        })
    return players


if __name__ == "__main__":
    try:
        players = load_from_sheets()
        print(f"Loaded {len(players)} players from Google Sheets")
    except Exception as e:
        print(f"Using sample data ({e})")
        players = [
            {"name":"Aarav Sharma",  "position":"GK",  "faculty":"BBA Sem 6",   "photo":""},
            {"name":"Bikash Thapa",  "position":"DEF", "faculty":"BCA Sem 4",   "photo":""},
            {"name":"Chirag Rai",    "position":"MID", "faculty":"BBA Sem 2",   "photo":""},
            {"name":"Dipesh Magar",  "position":"FWD", "faculty":"BBA Sem 8",   "photo":""},
        ]

    # Optional: filter by name arg
    if len(sys.argv) > 1:
        q = " ".join(sys.argv[1:]).lower()
        players = [p for p in players if q in p["name"].lower()]
        if not players:
            print("No match found."); sys.exit(1)

    print(f"\nGenerating {len(players)} card(s)...")
    generate_cards(players)
    print("\nDone. Cards saved in player_cards_pdf/")
