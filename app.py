import streamlit as st
import requests
from bs4 import BeautifulSoup
import pandas as pd
import numpy as np
import re
import time
from datetime import date
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.transforms import Affine2D
import japanize_matplotlib
import plotly.graph_objects as go

st.set_page_config(page_title="ボートレース可視化", layout="wide")

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
BOAT_COLORS = {1: "#FFFFFF", 2: "#1F2937", 3: "#D63333", 4: "#1E6FD9", 5: "#E6C730", 6: "#248C55"}
BOAT_LINE_COLORS = {1: "#94A3B8", 2: "#1F2937", 3: "#D63333", 4: "#1E6FD9", 5: "#CA8A04", 6: "#248C55"}
BOAT_NODE_COLORS = {1: "#CBD5E1", 2: "#1E293B", 3: "#EF4444", 4: "#2563EB", 5: "#EAB308", 6: "#16A34A"}
BOAT_TEXT_COLORS = {1: "#111827", 2: "#FFFFFF", 3: "#FFFFFF", 4: "#FFFFFF", 5: "#111827", 6: "#FFFFFF"}

JCD_MAP = {
    "浜名湖": "06", "びわこ": "11", "桐生": "01", "戸田": "02", "江戸川": "03",
    "平和島": "04", "多摩川": "05", "蒲郡": "07", "常滑": "08", "津": "09",
    "三国": "10", "住之江": "12", "尼崎": "13", "鳴門": "14", "丸亀": "15",
    "児島": "16", "宮島": "17", "徳山": "18", "下関": "19", "若松": "20",
    "芦屋": "21", "福岡": "22", "唐津": "23", "大村": "24"
}

def safe_get(url, retries=3, timeout=20):
    for _ in range(retries):
        try:
            res = requests.get(url, headers=HEADERS, timeout=timeout)
            res.encoding = res.apparent_encoding
            return res
        except requests.exceptions.RequestException:
            time.sleep(1.5)
    return None

def fetch_racelist(jcd, rno, hd):
    res = safe_get(f"https://www.boatrace.jp/owpc/pc/race/racelist?rno={rno}&jcd={jcd}&hd={hd}")
    if res is None: return None
    soup = BeautifulSoup(res.text, "html.parser")
    tbodies = soup.select("div.table1 table tbody.is-fs12")
    if len(tbodies) < 6: return None
    rows = []
    for idx, tb in enumerate(tbodies[:6], start=1):
        tds = tb.select("tr")[0].select("td")
        name_el = tb.select_one("div.is-fs18 a")
        name = name_el.get_text(strip=True) if name_el else f"{idx}号艇"
        st_text = tds[3].get_text(" ", strip=True)
        m_st = re.search(r"0\.\d{2}", st_text)
        m_nat = re.search(r"\d+\.\d+", tds[4].get_text(" ", strip=True))
        m_mot = re.findall(r"\d+\.\d+", tds[6].get_text(" ", strip=True))
        m_boat = re.findall(r"\d+\.\d+", tds[7].get_text(" ", strip=True))
        rows.append({
            "boat": idx, "name": name,
            "f_flag": "F" if re.search(r"F[1-9]", st_text) else "",
            "nat_win": float(m_nat.group()) if m_nat else np.nan,
            "mot_2r": float(m_mot[0]) if m_mot else np.nan,
            "boat_2r": float(m_boat[0]) if m_boat else np.nan,
            "avg_st": float(m_st.group()) if m_st else np.nan
        })
    return pd.DataFrame(rows)

def fetch_beforeinfo(jcd, rno, hd):
    res = safe_get(f"https://www.boatrace.jp/owpc/pc/race/beforeinfo?rno={rno}&jcd={jcd}&hd={hd}")
    ex_times, ex_st, ex_f = {}, {}, {}
    entry_order = [1, 2, 3, 4, 5, 6]
    if res is None: return ex_times, ex_st, ex_f, entry_order
    soup = BeautifulSoup(res.text, "html.parser")
    for tb in soup.select("table tbody.is-fs12"):
        tds = tb.select("tr")[0].select("td")
        if len(tds) >= 5 and tds[0].get_text(strip=True) in ["1","2","3","4","5","6"]:
            try: ex_times[int(tds[0].get_text(strip=True))] = float(tds[4].get_text(strip=True))
            except ValueError: pass
    st_rows = soup.select("div.table1_boatImage1")
    if len(st_rows) == 6:
        parsed_order = []
        for row in st_rows:
            num_el = row.select_one("span.table1_boatImage1Number")
            st_el = row.select_one("span.table1_boatImage1Time")
            if num_el:
                try:
                    b_num = int(num_el.get_text(strip=True))
                    parsed_order.append(b_num)
                    if st_el:
                        st_str = st_el.get_text(strip=True)
                        is_f = "F" in st_str
                        m = re.search(r"\.\d{2}", st_str)
                        if m:
                            val = float("0" + m.group())
                            ex_st[b_num] = -val if is_f else val
                            ex_f[b_num] = is_f
                except ValueError: pass
        if len(parsed_order) == 6:
            entry_order = parsed_order
    return ex_times, ex_st, ex_f, entry_order

def fetch_hamanako_original(date_str, rno):
    url = f"https://www.boatrace-hamanako.jp/modules/yosou/group-cyokuzen.php?day={date_str}&race={rno}&kind=2&if=1"
    res = safe_get(url)
    orig = {"lap": {}, "turn": {}, "straight": {}, "_debug_rows": []}
    if res is None:
        return orig
    soup = BeautifulSoup(res.text, "html.parser")

    rows = soup.select("div.category-oriten table tbody tr")
    for tr in rows:
        waku_el = tr.select_one("td.col1")
        lap_el = tr.select_one("td.col6")
        turn_el = tr.select_one("td.col7")
        str_el = tr.select_one("td.col8")
        if not waku_el:
            continue
        m_b = re.search(r"[1-6]", waku_el.get_text(strip=True))
        if not m_b:
            continue
        b = int(m_b.group())

        def to_float(el):
            if not el:
                return None
            m = re.search(r"\d+\.\d+", el.get_text(strip=True))
            return float(m.group()) if m else None

        v_lap = to_float(lap_el)
        v_turn = to_float(turn_el)
        v_str = to_float(str_el)
        if v_lap is not None:
            orig["lap"][b] = v_lap
        if v_turn is not None:
            orig["turn"][b] = v_turn
        if v_str is not None:
            orig["straight"][b] = v_str
        orig["_debug_rows"].append([b, v_lap, v_turn, v_str])

    return orig

def fetch_3t_odds(jcd, rno, hd):
    res = safe_get(f"https://www.boatrace.jp/owpc/pc/race/odds3t?rno={rno}&jcd={jcd}&hd={hd}")
    if res is None: return None
    soup = BeautifulSoup(res.text, "html.parser")
    cells = soup.select("td.oddsPoint")
    if len(cells) < 120: return None
    grid = []
    for c in cells[:120]:
        try: grid.append(float(c.get_text(strip=True)))
        except ValueError: grid.append(np.nan)
    return np.array(grid).reshape(20, 6).T.flatten()

def fetch_race_result(jcd, rno, hd):
    res = safe_get(f"https://www.boatrace.jp/owpc/pc/race/raceresult?rno={rno}&jcd={jcd}&hd={hd}")
    if res is None: return "通信タイムアウト", ""
    try:
        soup = BeautifulSoup(res.text, "html.parser")
        for tr in soup.select("table tr"):
            th = tr.find("th")
            if th and "3連単" in th.get_text():
                tds = tr.find_all("td")
                if len(tds) >= 2:
                    nums = re.findall(r"[1-6]", tds[0].get_text())
                    combo = "-".join(nums[:3]) if len(nums) >= 3 else "不明"
                    pay = re.sub(r"[^\d]", "", tds[1].get_text())
                    return combo, f"{int(pay)/100.0:.1f}倍" if pay else ""
        return "未確定", ""
    except Exception:
        return "取得エラー", ""

def calc_t_score(series, reverse=False):
    s = series.copy().astype(float)
    if s.isna().all() or s.std(ddof=0) == 0:
        return pd.Series([50.0]*len(s), index=s.index)
    s = s.fillna(s.mean())
    z = (s - s.mean()) / s.std(ddof=0)
    return 50.0 + 10.0 * (-z if reverse else z)

def norm_pos(val_dict, order, reverse=True):
    arr = np.array([val_dict.get(b, np.nan) for b in order], dtype=float)
    if np.all(np.isnan(arr)): return {b: 0.5 for b in order}
    valid = arr[~np.isnan(arr)]
    vmin, vmax = valid.min(), valid.max()
    if vmax == vmin: return {b: 0.5 for b in order}
    return {b: 0.5 if np.isnan(v) else ((1.0 - (v-vmin)/(vmax-vmin)) if reverse else (v-vmin)/(vmax-vmin)) for b, v in zip(order, arr)}

def get_best_boat(val_dict, order):
    valid = {b: val_dict[b] for b in order if b in val_dict and not np.isnan(val_dict[b])}
    if not valid: return None
    return min(valid, key=valid.get)

def draw_boat_polygon(ax, x, y, boat, angle_deg=0, is_best=False, is_f=False, scale=1.0):
    pts = np.array([
        [-0.46, -0.22], [0.14, -0.22], [0.42, -0.09],
        [0.52, 0.00], [0.42, 0.09], [0.14, 0.22], [-0.46, 0.22],
    ]) * scale
    edge_color = "#DC2626" if is_f else ("#EB8205" if is_best else "#6B7280")
    lw = 3.2 if (is_f or is_best) else 1.0
    trans = Affine2D().rotate_deg(angle_deg).translate(x, y) + ax.transData
    poly = patches.Polygon(pts, closed=True, facecolor=BOAT_COLORS[boat],
                           edgecolor=edge_color, linewidth=lw, transform=trans, zorder=6)
    ax.add_patch(poly)
    txt = f"{boat}F" if is_f else f"{boat}"
    ax.text(x - 0.05*scale*np.cos(np.deg2rad(angle_deg)),
            y - 0.05*scale*np.sin(np.deg2rad(angle_deg)),
            txt, color=BOAT_TEXT_COLORS[boat],
            ha="center", va="center", fontsize=9.5 if is_f else 11,
            fontweight="bold", zorder=7)

def build_course_map(place_name, rno, date_str, entry_order, ex_st, ex_f, ex_times, orig):
    fig, ax = plt.subplots(figsize=(10.5, 5.8), dpi=150)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    lane_color = "#B9D6F2"
    x_left, x_curve, gap, r_inner = 0.0, 9.0, 0.68, 1.65
    theta_arc = np.linspace(-np.pi/2, np.pi/2, 120)
    for i in range(6):
        r = r_inner + i * gap
        ax.plot([x_left, x_curve], [-r, -r], color=lane_color, lw=1.8, zorder=1)
        ax.plot(x_curve + r * np.cos(theta_arc), r * np.sin(theta_arc), color=lane_color, lw=1.8, zorder=1)
        ax.plot([x_left, x_curve], [r, r], color=lane_color, lw=1.8, zorder=1)

    x_split = 4.6
    r_outer = r_inner + 5 * gap
    ax.plot([x_split, x_split], [r_inner - 0.35, r_outer + 0.35],
            color="#94A3B8", lw=1.5, linestyle=(0, (4, 4)), zorder=2)

    ax.text(2.1, r_outer + 0.42, "← 展示", ha="center", va="bottom", fontsize=12, fontweight="bold", color="#111827")
    ax.text(6.8, r_outer + 0.42, "← 直線", ha="center", va="bottom", fontsize=12, fontweight="bold", color="#111827")
    ax.text(0.1, -r_outer - 0.45, "スタート →", ha="left", va="top", fontsize=12, fontweight="bold", color="#111827")

    ax.scatter([x_curve], [0], s=420, color="#EB8205", zorder=4)
    ax.text(x_curve - 0.48, 0.0, "まわり足", ha="right", va="center", fontsize=12, fontweight="bold", color="#111827")

    p_st = norm_pos(ex_st, entry_order, reverse=True)
    best_st = get_best_boat(ex_st, entry_order)
    for i, b in enumerate(entry_order):
        r = r_inner + i * gap
        draw_boat_polygon(ax, 2.6 + p_st[b]*4.8, -r, b, angle_deg=0, is_best=(b == best_st), is_f=ex_f.get(b, False), scale=0.92)

    p_turn = norm_pos(orig["turn"], entry_order, reverse=True)
    best_turn = get_best_boat(orig["turn"], entry_order)
    for i, b in enumerate(entry_order):
        r = r_inner + i * gap
        th_deg = -58 + p_turn[b] * 116
        th_rad = np.deg2rad(th_deg)
        draw_boat_polygon(ax, x_curve + r*np.cos(th_rad), r*np.sin(th_rad), b, angle_deg=th_deg+90, is_best=(b == best_turn), scale=0.90)

    p_str = norm_pos(orig["straight"], entry_order, reverse=True)
    best_str = get_best_boat(orig["straight"], entry_order)
    for i, b in enumerate(entry_order):
        r = r_inner + i * gap
        draw_boat_polygon(ax, 8.0 - p_str[b]*2.8, r, b, angle_deg=180, is_best=(b == best_str), scale=0.92)

    p_ex = norm_pos(ex_times, entry_order, reverse=True)
    best_ex = get_best_boat(ex_times, entry_order)
    for i, b in enumerate(entry_order):
        r = r_inner + i * gap
        draw_boat_polygon(ax, 3.8 - p_ex[b]*3.1, r, b, angle_deg=180, is_best=(b == best_ex), scale=0.92)

    ax.text(1.2, 0.72, "一周の順位（左が速い）", ha="left", va="bottom", fontsize=12, fontweight="bold", color="#111827")
    lap_valid = [(b, orig["lap"][b]) for b in entry_order if b in orig["lap"] and not np.isnan(orig["lap"][b])]
    if len(lap_valid) > 0:
        lap_valid.sort(key=lambda t: t[1])
        top_time = lap_valid[0][1]
        for rank_idx, (b, val) in enumerate(lap_valid):
            cx, cy = 1.6 + rank_idx * 1.05, -0.10
            is_top = (rank_idx == 0)
            circ = patches.Circle((cx, cy), radius=0.40, facecolor=BOAT_COLORS[b],
                                  edgecolor="#EB8205" if is_top else "#6B7280",
                                  linewidth=3.2 if is_top else 1.2, zorder=5)
            ax.add_patch(circ)
            ax.text(cx, cy, f"{b}", color=BOAT_TEXT_COLORS[b], ha="center", va="center", fontsize=12, fontweight="bold", zorder=6)
            diff_txt = "1位" if is_top else f"+{val - top_time:.2f}"
            ax.text(cx, cy - 0.62, diff_txt, color="#4B5563", ha="center", va="top", fontsize=9.5, zorder=6)
    else:
        ax.text(1.6, -0.10, "※オリジナル展示 未取得", ha="left", va="center", fontsize=10, color="#64748B")

    entry_str = "".join(str(b) for b in entry_order)
    ax.set_title(f"{place_name} {rno}R（{date_str}）進入隊形: {entry_str}", fontsize=11, color="#475569", loc="right", pad=8)
    ax.set_xlim(-0.6, x_curve + r_outer + 0.7)
    ax.set_ylim(-r_outer - 1.1, r_outer + 1.0)
    ax.set_aspect("equal")
    ax.axis("off")
    plt.tight_layout()
    return fig

def calc_equal_payout(df_sel, budget):
    valid = df_sel[df_sel["odds"].notna() & (df_sel["odds"] > 0)].copy()
    if valid.empty or budget <= 0:
        return valid, 0.0
    inv = 1.0 / valid["odds"]
    raw_sum = inv.sum()
    syn_odds = 1.0 / raw_sum if raw_sum > 0 else 0.0
    ideal = (inv / raw_sum) * budget
    alloc = np.maximum(100, np.round(ideal / 100.0) * 100).astype(int)
    valid["配分(円)"] = alloc
    valid["想定払戻(円)"] = (valid["配分(円)"] * valid["odds"]).round().astype(int)
    return valid, syn_odds

# ==========================================
# アプリ画面 UI
# ==========================================
st.title("ボートレース 可視化")

col1, col2, col3 = st.columns(3)
with col1:
    place_name = st.selectbox("場所", list(JCD_MAP.keys()), index=0)
with col2:
    target_date = st.date_input("日付", value=date.today())
with col3:
    rno = st.selectbox("レース", list(range(1, 13)), index=0)

min_prob = 0.003

if st.button("図を表示する", type="primary", use_container_width=True):
    jcd = JCD_MAP[place_name]
    date_str = target_date.strftime("%Y%m%d")

    with st.spinner(f"{place_name} {rno}R のデータを取得中..."):
        df = fetch_racelist(jcd, rno, date_str)
        if df is None:
            st.error(f"{date_str} {place_name} {rno}R の出走表が取得できませんでした（非開催日・未発表の可能性があります）。")
            st.session_state.pop("race_data", None)
        else:
            ex_times, ex_st, ex_f, entry_order = fetch_beforeinfo(jcd, rno, date_str)
            orig = fetch_hamanako_original(date_str, rno) if jcd == "06" else {"lap": {}, "turn": {}, "straight": {}, "_debug_rows": []}
            odds_arr = fetch_3t_odds(jcd, rno, date_str)
            combo_str, payout_str = fetch_race_result(jcd, rno, date_str) if odds_arr is not None else ("", "")

            st.session_state["race_data"] = {
                "place_name": place_name, "rno": rno, "date_str": date_str,
                "df": df, "ex_times": ex_times, "ex_st": ex_st, "ex_f": ex_f,
                "entry_order": entry_order, "orig": orig, "odds_arr": odds_arr,
                "combo_str": combo_str, "payout_str": payout_str
            }

if "race_data" in st.session_state:
    rd = st.session_state["race_data"]
    p_name, r_no, d_str = rd["place_name"], rd["rno"], rd["date_str"]
    df = rd["df"].copy()
    ex_times, ex_st, ex_f, entry_order, orig = rd["ex_times"], rd["ex_st"], rd["ex_f"], rd["entry_order"], rd["orig"]
    odds_arr = rd["odds_arr"]

    # ① コース上タイム配置図
    st.subheader("① コース上タイム配置図")
    fig_map = build_course_map(p_name, r_no, d_str, entry_order, ex_st, ex_f, ex_times, orig)
    st.pyplot(fig_map)
    plt.close(fig_map)

    with st.expander("取得データ確認（オリジナル展示・展示・ST）"):
        st.write({
            "進入": entry_order, "展示ST": ex_st, "展示": ex_times,
            "一周": orig["lap"], "回り足": orig["turn"], "直線": orig["straight"],
        })
        if orig.get("_debug_rows"):
            st.write("浜名湖オリジナル展示 取得行:", orig["_debug_rows"])

    # ② 偏差値レーダーチャート
    st.subheader("② 6艇偏差値レーダー")
    df["ex_time"] = df["boat"].map(ex_times)
    df["s_nat"]  = calc_t_score(df["nat_win"], reverse=False)
    df["s_mot"]  = calc_t_score(df["mot_2r"],  reverse=False)
    df["s_boat"] = calc_t_score(df["boat_2r"], reverse=False)
    df["s_st"]   = calc_t_score(df["avg_st"],  reverse=True)
    df["s_ex"]   = calc_t_score(df["ex_time"], reverse=True) if df["ex_time"].notna().any() else 50.0
    ex_note = "展示反映済" if df["ex_time"].notna().any() else "展示未公開"
    cats = ["全国勝率", "モーター2連", "ボート2連", "平均ST", "展示タイム"]

    fig_r = go.Figure()
    for _, row in df.iterrows():
        b = int(row["boat"])
        vals = [row["s_nat"], row["s_mot"], row["s_boat"], row["s_st"], row["s_ex"]]
        lbl = f"{b}号艇 {row['name']}" + (f"({row['f_flag']})" if row["f_flag"] else "")
        fig_r.add_trace(go.Scatterpolar(
            r=vals + [vals[0]], theta=cats + [cats[0]], mode="lines+markers", name=lbl,
            line=dict(color=BOAT_LINE_COLORS[b], width=2.8),
            marker=dict(color=BOAT_COLORS[b], size=6.5, line=dict(color=BOAT_LINE_COLORS[b], width=1.4)),
            fill="none", hovertemplate=f"<b>{lbl}</b><br>%{{theta}}: 偏差値 %{{r:.1f}}<extra></extra>"
        ))
    fig_r.update_layout(
        title=dict(text=f"{p_name} {r_no}R（{ex_note}）", font=dict(size=14)),
        polar=dict(bgcolor="#E2E8F0",
                   radialaxis=dict(visible=True, range=[25, 75], tickvals=[30,40,50,60,70], gridcolor="#FFFFFF", linecolor="#94A3B8"),
                   angularaxis=dict(tickfont=dict(size=11.5, color="#1E293B"), gridcolor="#FFFFFF", linecolor="#94A3B8")),
        legend=dict(orientation="h", yanchor="top", y=-0.12, xanchor="center", x=0.5, font=dict(size=10.5)),
        height=490, margin=dict(l=35, r=35, t=45, b=95)
    )
    st.plotly_chart(fig_r, use_container_width=True)

    # ③ オッズ構造可視化 & ④ 買い目フォーメーション & ⑤ 複数展開の比較 早見表
    if odds_arr is None:
        st.info(f"{p_name} {r_no}R の3連単オッズが未公開・または取得できませんでした。")
    else:
        combo_str, payout_str = rd["combo_str"], rd["payout_str"]
        res_lbl = f"結果: {combo_str}（{payout_str}）" if payout_str else f"結果: {combo_str}"

        combos = [{"first": f, "second": s, "third": t} for f in range(1,7) for s in range(1,7) if s!=f for t in range(1,7) if t not in (f,s)]
        df_o = pd.DataFrame(combos)
        df_o["combo"] = df_o["first"].astype(str) + "-" + df_o["second"].astype(str) + "-" + df_o["third"].astype(str)
        df_o["odds"] = odds_arr
        df_o["raw_prob"] = np.where(df_o["odds"].notna() & (df_o["odds"] > 0), 1.0 / df_o["odds"], 0.0)
        tot = df_o["raw_prob"].sum()

        if tot > 0:
            df_o["prob"] = df_o["raw_prob"] / tot
            p_f = df_o.groupby("first")["prob"].sum().to_dict()
            angs = np.linspace(np.pi/2, np.pi/2 - 2*np.pi, 6, endpoint=False)
            pos = {i+1: (np.cos(angs[i]), np.sin(angs[i])) for i in range(6)}
            df_p = df_o[df_o["prob"] >= min_prob].copy()

            st.subheader("③-1 1着同士の優劣ネットワーク")
            fig_n = go.Figure()
            fig_n.add_trace(go.Scatter(
                x=[pos[i][0] for i in range(1,7)], y=[pos[i][1] for i in range(1,7)],
                mode="markers+text",
                marker=dict(size=[28 + p_f[i]*85 for i in range(1,7)],
                            color=[BOAT_NODE_COLORS[i] for i in range(1,7)],
                            line=dict(width=2.2, color="#334155")),
                text=[f"<b>{i}</b><br>{p_f[i]*100:.1f}%" for i in range(1,7)],
                textfont=dict(size=11, color=[BOAT_TEXT_COLORS[i] for i in range(1,7)]),
                textposition="middle center", showlegend=False
            ))
            ann = []
            for i in range(1,7):
                for j in range(1,7):
                    if i == j: continue
                    diff = p_f[j] - p_f[i]
                    if diff >= 0.03:
                        x0, y0 = pos[i]; x1, y1 = pos[j]
                        vx, vy = x1-x0, y1-y0; dist = np.hypot(vx, vy); sh = 0.24
                        ann.append(dict(
                            ax=x0+(vx/dist)*sh, ay=y0+(vy/dist)*sh, axref="x", ayref="y",
                            x=x1-(vx/dist)*sh, y=y1-(vy/dist)*sh, xref="x", yref="y",
                            showarrow=True, arrowhead=3, arrowsize=1.2,
                            arrowwidth=np.clip(diff*12, 1.0, 6.0),
                            arrowcolor=f"rgba(220,38,38,{np.clip(diff*2.2, 0.25, 0.85):.2f})"
                        ))
            fig_n.update_layout(
                title=dict(text=res_lbl, font=dict(size=13.5)),
                annotations=ann,
                xaxis=dict(range=[-1.4,1.4], showgrid=False, zeroline=False, showticklabels=False),
                yaxis=dict(range=[-1.4,1.4], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="x", scaleratio=1),
                plot_bgcolor="#F1F5F9", height=440, margin=dict(l=15, r=15, t=40, b=15)
            )
            st.plotly_chart(fig_n, use_container_width=True)

            st.subheader("③-2 1着→2着→3着 貫通フロー図")
            fig_f = go.Figure(go.Parcats(
                dimensions=[
                    {"label": "1着", "values": [f"{x}号艇" for x in df_p["first"]], "categoryorder": "category ascending"},
                    {"label": "2着", "values": [f"{x}号艇" for x in df_p["second"]], "categoryorder": "category ascending"},
                    {"label": "3着", "values": [f"{x}号艇" for x in df_p["third"]], "categoryorder": "category ascending"},
                ],
                counts=df_p["prob"]*100,
                line=dict(color=df_p["first"],
                          colorscale=[[0.0,"#CBD5E1"],[0.2,"#1E293B"],[0.4,"#EF4444"],[0.6,"#2563EB"],[0.8,"#EAB308"],[1.0,"#16A34A"]],
                          shape="hspline"),
                arrangement="freeform"
            ))
            fig_f.update_layout(
                title=dict(text=res_lbl, font=dict(size=13.5)),
                height=500, margin=dict(l=20, r=20, t=40, b=20)
            )
            st.plotly_chart(fig_f, use_container_width=True)

            # ④ 買い目フォーメーション＆合成オッズ
            st.divider()
            st.subheader("④ 買い目フォーメーション・合成オッズ・資金配分")

            f_col1, f_col2, f_col3 = st.columns(3)
            with f_col1:
                sel_1 = st.multiselect("1着候補", [1, 2, 3, 4, 5, 6], default=[1])
            with f_col2:
                sel_2 = st.multiselect("2着候補", [1, 2, 3, 4, 5, 6], default=[2, 3])
            with f_col3:
                sel_3 = st.multiselect("3着候補", [1, 2, 3, 4, 5, 6], default=[2, 3, 4, 5])

            budget = st.number_input("予算（円・100円単位で均等払戻配分）", min_value=100, max_value=100000, value=1000, step=100)

            df_sel = df_o[
                df_o["first"].isin(sel_1) &
                df_o["second"].isin(sel_2) &
                df_o["third"].isin(sel_3)
            ].copy()

            if df_sel.empty:
                st.warning("有効な組み合わせがありません（1着・2着・3着に重複がないように選んでください）。")
            else:
                df_alloc, syn_odds = calc_equal_payout(df_sel, budget)
                tot_prob = df_alloc["prob"].sum() * 100
                actual_spend = int(df_alloc["配分(円)"].sum())

                m1, m2, m3, m4 = st.columns(4)
                m1.metric("合計点数", f"{len(df_alloc)} 点")
                m2.metric("合成オッズ", f"{syn_odds:.2f} 倍")
                m3.metric("合計市場確率", f"{tot_prob:.1f} %")
                m4.metric("実投資額", f"{actual_spend:,} 円")

                if syn_odds < 1.5 and syn_odds > 0:
                    st.warning("合成オッズが低めです（トリガミ・薄利に注意）。点数を絞るか見送りも検討してください。")

                disp = df_alloc[["combo", "odds", "prob", "配分(円)", "想定払戻(円)"]].copy()
                disp["市場確率(%)"] = (disp["prob"] * 100).round(1)
                disp = disp.rename(columns={"combo": "買い目", "odds": "オッズ"})
                disp = disp[["買い目", "オッズ", "市場確率(%)", "配分(円)", "想定払戻(円)"]].sort_values("オッズ")

                st.dataframe(disp, use_container_width=True, hide_index=True)

                # ==========================================
                # ⑤ 複数展開の比較 早見表（独立管理）
                # ==========================================
                st.divider()
                st.subheader("⑤ 複数展開の比較 早見表")

                race_key = f"{p_name}_{r_no}_{d_str}"
                if st.session_state.get("compare_race_key") != race_key:
                    st.session_state["compare_scenarios"] = []
                    st.session_state["compare_race_key"] = race_key

                sc_col1, sc_col2 = st.columns([3, 1])
                with sc_col1:
                    default_name = f"{''.join(map(str, sel_1))}-{''.join(map(str, sel_2))}-{''.join(map(str, sel_3))}"
                    sc_name = st.text_input(
                        "保存する展開の名前（例：イン逃げ、4カドまくり等）",
                        value=default_name,
                        key=f"sc_name_{race_key}"
                    )
                with sc_col2:
                    st.write("")
                    st.write("")
                    if st.button("＋ この展開を追加", use_container_width=True):
                        combos_list = df_alloc["combo"].tolist()
                        st.session_state["compare_scenarios"].append({
                            "name": sc_name,
                            "combos": combos_list,
                            "count": len(df_alloc),
                            "syn_odds": syn_odds,
                            "prob_pct": tot_prob,
                        })

                scenarios = st.session_state.get("compare_scenarios", [])
                if not scenarios:
                    st.info("④で買い目を選んで「＋ この展開を追加」を押すと、ここに早見表が作成されます。")
                else:
                    tbl_rows = []
                    all_combos = set()
                    for i, sc in enumerate(scenarios):
                        all_combos.update(sc["combos"])
                        tbl_rows.append({
                            "No": i + 1,
                            "展開名": sc["name"],
                            "点数": f"{sc['count']} 点",
                            "合成オッズ": f"{sc['syn_odds']:.2f} 倍",
                            "市場確率": f"{sc['prob_pct']:.1f} %",
                            "買い目": ", ".join(sc["combos"][:10]) + ("..." if len(sc["combos"]) > 10 else ""),
                        })
                    st.dataframe(pd.DataFrame(tbl_rows), use_container_width=True, hide_index=True)

                    df_union = df_o[df_o["combo"].isin(all_combos)].copy()
                    df_u_alloc, u_syn_odds = calc_equal_payout(df_union, budget)
                    u_prob_pct = df_u_alloc["prob"].sum() * 100

                    st.caption("▼ 登録した全展開をまとめて買った場合（重複買い目は自動除外）")
                    um1, um2, um3 = st.columns(3)
                    um1.metric("合算点数（重複なし）", f"{len(df_u_alloc)} 点")
                    um2.metric("合算 合成オッズ", f"{u_syn_odds:.2f} 倍")
                    um3.metric("合算 市場確率", f"{u_prob_pct:.1f} %")

                    d_col1, d_col2 = st.columns([3, 1])
                    with d_col1:
                        del_idx = st.selectbox(
                            "削除する展開を選択",
                            options=list(range(len(scenarios))),
                            format_func=lambda idx: f"{idx + 1}. {scenarios[idx]['name']} ({scenarios[idx]['count']}点)",
                            label_visibility="collapsed"
                        )
                    with d_col2:
                        if st.button("選択した展開を削除", use_container_width=True):
                            st.session_state["compare_scenarios"].pop(del_idx)
                            st.rerun()

                    if st.button("早見表をすべてクリア", type="secondary"):
                        st.session_state["compare_scenarios"] = []
                        st.rerun()
