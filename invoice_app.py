import streamlit as st
import json, os, datetime, re
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import io

# ── 字體 ──────────────────────────────────────────────────────────
FONT_PATHS = [
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "C:/Windows/Fonts/msjh.ttc",
    "C:/Windows/Fonts/mingliu.ttc",
]
def register_font():
    for p in FONT_PATHS:
        if os.path.exists(p):
            try:
                if "ZH" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("ZH", p))
                    pdfmetrics.registerFont(TTFont("ZH-Bold", p))
                return True
            except: continue
    return False

FONT_OK = register_font()
FONT    = "ZH"      if FONT_OK else "Helvetica"
FONT_B  = "ZH-Bold" if FONT_OK else "Helvetica-Bold"

RECORDS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "invoice_records.json")

# ── 工具 ──────────────────────────────────────────────────────────
def num_to_chinese(n):
    if n == 0: return "零"
    digits = ["零","壹","貳","參","肆","伍","陸","柒","捌","玖"]
    units  = ["","拾","佰","仟"]; big = ["","萬","億"]
    parts, tmp = [], n
    while tmp > 0: parts.append(tmp % 10000); tmp //= 10000
    result = ""
    for i in range(len(parts)-1, -1, -1):
        p, seg = parts[i], ""
        for j in range(3,-1,-1):
            d = (p//(10**j))%10
            if d > 0: seg += digits[d]+units[j]
            elif seg and not seg.endswith("零"): seg += "零"
        seg = seg.rstrip("零")
        if seg: result += seg + big[i]
    return re.sub(r"零+","零",result)

def roc_today():
    t = datetime.date.today()
    return t.year-1911, t.month, t.day

def load_records():
    if os.path.exists(RECORDS_FILE):
        with open(RECORDS_FILE,"r",encoding="utf-8") as f: return json.load(f)
    return []

def save_records(records):
    with open(RECORDS_FILE,"w",encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

TAX_MAP = {"應稅 (5%)": ("1",0.05), "零稅率": ("2",0.0), "免稅": ("3",0.0)}

def calc_totals(items, rate):
    """輸入含稅總額，反推未稅金額與稅金"""
    total = sum(round(i["qty"]*i["price"]) for i in items)
    if rate > 0:
        subtotal = round(total / (1 + rate))
        tax = total - subtotal
    else:
        subtotal = total
        tax = 0
    return subtotal, tax, total

def excl_price(price, rate):
    """含稅單價換算未稅單價"""
    if rate > 0:
        return round(price / (1 + rate))
    return int(price)

# ── PDF ───────────────────────────────────────────────────────────
def generate_pdf_bytes(record):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    L=25*mm; R=W-25*mm; TW=R-L

    def zh(sz, bold=False): c.setFont(FONT_B if bold else FONT, sz)
    def hline(y): c.setLineWidth(0.4); c.line(L,y,R,y)
    def vline(x,y1,y2): c.setLineWidth(0.4); c.line(x,y1,x,y2)

    y = H-18*mm
    zh(18, bold=True)
    c.drawCentredString(W/2, y, "統  一  發  票（三 聯 式）")
    y -= 9*mm; zh(10)
    c.setFillColorRGB(0.8,0,0)
    c.drawCentredString(W/2, y, f"——{record['year']}年  {record['month_start']}、{record['month_end']} 月份")
    c.setFillColorRGB(0,0,0)
    y -= 5*mm; hline(y); y -= 7*mm

    ty,tm,td = roc_today()
    zh(10)
    c.drawString(L, y, f"買 受 人：{record['buyer']}")
    c.drawString(L+95*mm, y, f"中華民國 {ty} 年 {tm} 月 {td} 日")
    y -= 7*mm
    c.drawString(L, y, f"統 一 編 號：{record.get('taxid') or '（免填）'}")
    y -= 7*mm
    c.drawString(L, y, f"地      址：{record.get('address') or '（可省略）'}")
    y -= 5*mm

    TABLE_TOP = y; ROW_H = 8*mm
    N_ROWS = max(6, len(record["items"])+2); TABLE_H = ROW_H*(N_ROWS+1)
    cx = [L, L+68*mm, L+84*mm, L+110*mm, L+136*mm, R]

    c.setLineWidth(0.5)
    c.rect(L, TABLE_TOP-TABLE_H, TW, TABLE_H, stroke=1, fill=0)
    zh(9, bold=True)
    for i, h in enumerate(["品            名","數量","單  價","金  額","備注"]):
        c.drawCentredString((cx[i]+cx[i+1])/2, TABLE_TOP-ROW_H+2.5*mm, h)
    c.line(L, TABLE_TOP-ROW_H, R, TABLE_TOP-ROW_H)
    for x in cx[1:-1]: vline(x, TABLE_TOP-TABLE_H, TABLE_TOP)

    zh(9); row_y = TABLE_TOP-ROW_H
    rate = {"1":0.05,"2":0.0,"3":0.0}.get(record.get("tax_mode","1"),0.05)
    for item in record["items"]:
        row_y -= ROW_H
        unit_excl = excl_price(item["price"], rate)
        amt_excl  = round(item["qty"] * unit_excl)
        c.drawString(cx[0]+2, row_y+2.5*mm, str(item["name"])[:20])
        c.drawRightString(cx[2]-2, row_y+2.5*mm, f"{item['qty']:g}")
        c.drawRightString(cx[3]-2, row_y+2.5*mm, f"{unit_excl:,}")
        c.drawRightString(cx[4]-2, row_y+2.5*mm, f"{amt_excl:,}")

    # 空白列畫斜線（金額欄）
    empty_start_y = row_y - ROW_H
    if empty_start_y > TABLE_TOP - TABLE_H:
        c.setLineWidth(0.4)
        c.line(cx[3], empty_start_y, cx[4], TABLE_TOP - TABLE_H)
        c.line(cx[3], TABLE_TOP - TABLE_H, cx[4], empty_start_y)

    # 備注欄右側：營業人蓋章文字框
    stamp_x = cx[4]+1; stamp_top = TABLE_TOP - ROW_H; stamp_bot = TABLE_TOP - TABLE_H
    stamp_mid_x = (stamp_x + R) / 2
    stamp_mid_y = (stamp_top + stamp_bot) / 2
    zh(7)
    c.setFillColorRGB(0,0,0)
    c.drawCentredString(stamp_mid_x, stamp_mid_y + 2, "營業人蓋用統一")
    c.drawCentredString(stamp_mid_x, stamp_mid_y - 6, "發票專用章")

    y = TABLE_TOP-TABLE_H-6*mm
    subtotal,tax,total = record["subtotal"],record["tax"],record["total"]
    tax_label = record["tax_name"]
    zh(10)
    for label, val in [("銷  售  額  合  計",f"{subtotal:,}"), (f"營  業  稅  （{tax_label} ✓）",f"{tax:,}")]:
        c.drawString(L, y, label); c.drawRightString(R-42*mm, y, val)
        y -= 1.5*mm; hline(y); y -= 6*mm
    zh(12, bold=True)
    c.drawString(L, y, "總              計"); c.drawRightString(R-42*mm, y, f"{total:,}")
    y -= 1.5*mm; c.setLineWidth(1); hline(y); c.setLineWidth(0.4); y -= 7*mm
    zh(9)
    c.drawString(L, y, f"總計新臺幣（中文大寫）  {num_to_chinese(total)} 元")
    y -= 7*mm
    if record.get("note"):
        c.drawString(L, y, f"備注：{record['note']}"); y -= 7*mm
    y -= 3*mm; zh(7); c.setFillColorRGB(0.45,0.45,0.45)
    c.drawString(L, y, "※應稅、零稅率、免稅之銷售額應分別開立統一發票，並應於各該欄打「✓」。")
    c.drawRightString(R, y, "第  聯")
    c.save(); buf.seek(0)
    return buf.read()

# ── Streamlit UI ──────────────────────────────────────────────────
st.set_page_config(page_title="統一發票開立系統", page_icon="🧾", layout="wide")

st.markdown("""
<style>
.big-title { font-size: 26px; font-weight: 700; margin-bottom: 4px; }
.sub-title { font-size: 14px; color: #888; margin-bottom: 1.5rem; }
.total-box { background: #f8f9fa; border-radius: 10px; padding: 16px 20px; margin-top: 12px; }
.total-row { display: flex; justify-content: space-between; font-size: 15px; padding: 4px 0; color: #555; }
.total-main { display: flex; justify-content: space-between; font-size: 20px; font-weight: 700; padding-top: 10px; margin-top: 6px; border-top: 1px solid #ddd; }
.record-card { background: white; border: 1px solid #eee; border-radius: 10px; padding: 12px 16px; margin-bottom: 8px; }
</style>
""", unsafe_allow_html=True)

tab1, tab2 = st.tabs(["🧾 開立發票", "📋 發票記錄"])

# ══ Tab 1：開立發票 ════════════════════════════════════════════════
with tab1:
    st.markdown('<div class="big-title">統一發票開立系統</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">台灣三聯式統一發票</div>', unsafe_allow_html=True)

    col_l, col_r = st.columns([3, 2])

    with col_l:
        st.subheader("買受人資料")
        c1, c2 = st.columns(2)
        with c1: buyer = st.text_input("買受人（公司名稱）*", placeholder="安安吉國際有限公司")
        with c2: taxid = st.text_input("統一編號", placeholder="90611122", max_chars=8)

        address = st.text_input("地址（選填）", placeholder="台北市大安區...")

        ry, rm, _ = roc_today()
        c3, c4, c5 = st.columns(3)
        with c3: year   = st.number_input("民國年", value=ry, min_value=100, max_value=200)
        with c4: m_start = st.number_input("月份起", value=rm, min_value=1, max_value=12)
        with c5: m_end   = st.number_input("月份迄", value=min(rm+1,12), min_value=1, max_value=12)

        st.subheader("稅別")
        tax_label = st.radio("", list(TAX_MAP.keys()), horizontal=True, label_visibility="collapsed")
        tax_key, tax_rate = TAX_MAP[tax_label]

        st.subheader("品項明細")
        if "inv_items" not in st.session_state:
            st.session_state.inv_items = [{"name":"","qty":1,"price":0}]

        header = st.columns([3, 1, 1.5, 1.5, 0.5])
        for h, col in zip(["品名","數量","含稅單價","金額(未稅)",""], header):
            col.markdown(f"<small style='color:#888'>{h}</small>", unsafe_allow_html=True)

        to_delete = None
        for idx, item in enumerate(st.session_state.inv_items):
            cols = st.columns([3, 1, 1.5, 1.5, 0.5])
            item["name"]  = cols[0].text_input("品名",  value=item["name"],  key=f"n{idx}", label_visibility="collapsed", placeholder="品名")
            item["qty"]   = cols[1].number_input("數量", value=float(item["qty"]),  key=f"q{idx}", label_visibility="collapsed", min_value=0.0, step=1.0)
            item["price"] = cols[2].number_input("含稅單價", value=float(item["price"]), key=f"p{idx}", label_visibility="collapsed", min_value=0.0, step=1.0)
            amt_excl = round(item["qty"] * excl_price(item["price"], tax_rate))
            cols[3].markdown(f"<div style='padding-top:8px;text-align:right;font-weight:500'>{amt_excl:,}</div>", unsafe_allow_html=True)
            if cols[4].button("✕", key=f"del{idx}"): to_delete = idx

        if to_delete is not None:
            st.session_state.inv_items.pop(to_delete); st.rerun()

        if st.button("＋ 新增品項"):
            st.session_state.inv_items.append({"name":"","qty":1,"price":0}); st.rerun()

        st.subheader("備注")
        note = st.text_area("備注（選填）", placeholder="例：感謝惠顧", label_visibility="collapsed", height=70)

    with col_r:
        st.subheader("金額合計")
        valid_items = [i for i in st.session_state.inv_items if i["name"] and i["price"]>0]
        subtotal, tax, total = calc_totals(valid_items, tax_rate) if valid_items else (0,0,0)

        st.markdown(f"""
        <div class="total-box">
          <div class="total-row"><span>銷售額合計</span><span>NT$ {subtotal:,}</span></div>
          <div class="total-row"><span>營業稅（{tax_label}）</span><span>NT$ {tax:,}</span></div>
          <div class="total-main"><span>總計</span><span>NT$ {total:,}</span></div>
        </div>
        """, unsafe_allow_html=True)

        if total > 0:
            chinese = num_to_chinese(total)
            st.caption(f"中文大寫：{chinese}元")

        st.divider()

        generate_btn = st.button("🧾 產生發票 PDF", type="primary", use_container_width=True)

        if generate_btn:
            if not buyer:
                st.error("請填寫買受人名稱")
            elif not valid_items:
                st.error("請至少填寫一個品項（含品名與單價）")
            else:
                record = {
                    "id":          int(datetime.datetime.now().timestamp()*1000),
                    "buyer":       buyer,
                    "taxid":       taxid,
                    "year":        str(int(year)),
                    "month_start": str(int(m_start)),
                    "month_end":   str(int(m_end)),
                    "tax_mode":    tax_key,
                    "tax_name":    tax_label,
                    "items":       valid_items,
                    "subtotal":    subtotal,
                    "tax":         tax,
                    "total":       total,
                    "address":     address,
                    "note":        note,
                    "created_at":  datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
                pdf_bytes = generate_pdf_bytes(record)
                records = load_records(); records.insert(0, record); save_records(records)

                fname = f"invoice_{buyer}_{record['created_at'][:10]}.pdf"
                st.success("✅ 發票產生成功！已儲存至記錄。")
                st.download_button(
                    label="⬇️ 下載發票 PDF",
                    data=pdf_bytes,
                    file_name=fname,
                    mime="application/pdf",
                    use_container_width=True,
                )

        st.subheader("填寫提醒")
        st.info("📌 記得在發票上蓋營業人專用章！")
        st.caption("發票開立後請妥善保存，可至「發票記錄」頁面查閱歷史記錄。")

# ══ Tab 2：發票記錄 ════════════════════════════════════════════════
with tab2:
    st.subheader("發票記錄")
    records = load_records()

    if not records:
        st.info("尚無發票記錄，請先至「開立發票」頁面開立。")
    else:
        total_amt = sum(r["total"] for r in records)
        m1, m2, m3 = st.columns(3)
        m1.metric("發票總張數", f"{len(records)} 張")
        m2.metric("合計金額", f"NT$ {total_amt:,}")
        m3.metric("最近開立", records[0]["created_at"])

        st.divider()

        del_idx = None
        for i, r in enumerate(records):
            with st.expander(f"#{i+1}  {r['buyer']}  ｜  NT$ {r['total']:,}  ｜  {r['created_at']}"):
                c1, c2 = st.columns(2)
                c1.write(f"**買受人：** {r['buyer']}")
                c1.write(f"**統一編號：** {r.get('taxid') or '（無）'}")
                c1.write(f"**月份：** {r['year']}年 {r['month_start']}-{r['month_end']}月")
                c1.write(f"**稅別：** {r['tax_name']}")
                c2.write(f"**銷售額：** NT$ {r['subtotal']:,}")
                c2.write(f"**營業稅：** NT$ {r['tax']:,}")
                c2.write(f"**總計：** NT$ {r['total']:,}")
                if r.get("note"): c2.write(f"**備注：** {r['note']}")

                col_a, col_b = st.columns(2)
                pdf_bytes = generate_pdf_bytes(r)
                col_a.download_button(
                    "⬇️ 下載 PDF", data=pdf_bytes,
                    file_name=f"invoice_{r['buyer']}_{r['created_at'][:10]}.pdf",
                    mime="application/pdf", key=f"dl{i}"
                )
                if col_b.button("🗑️ 刪除此筆", key=f"del_rec{i}"):
                    del_idx = i

        if del_idx is not None:
            records.pop(del_idx); save_records(records); st.rerun()
