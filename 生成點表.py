#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 ArcGIS Web Map JSON（polycch.maps.arcgis.com, item 825e70cc…）抽出全部点位，
join 回 shj_master_54_final.csv，产出 ArcGIS 可直接发布点表。

用法：python3 build_points.py <webmap_raw.json> <shj_master_54_final.csv>
輸出：shj_points_arcgis.csv / point_qa.txt（並改寫 master 的 province_list、province_n）
"""
import json, math, csv, sys
from collections import Counter, defaultdict
from pathlib import Path

R = 6378137.0

# 圖層標題（去掉（色）後）→ row_id；同層多植物用逗號分隔（三者皆為同一現代種，分布本就一致）
LAYER2ID = {
    "杜衡/無名草": ("11", "50"), "无条1": ("12",), "丹木2": ("19",), "无名木2": ("20",),
    "嘉果": ("14",), "嘉榮": ("40",), "櫰木": ("18",), "鬼草": ("25",), "茇": ("30",),
    "𦵧": ("49",), "無條": ("36",), "條1": ("06",), "桂竹": ("54",), "黃棘": ("35",),
    "蒙木": ("38",), "黃雚": ("08",), "萆荔": ("04",),
    "白䓘": ("03",), "文莖": ("05",), "祝餘": ("01",), "焉酸": ("34",),
    "莽草/芒草": ("51", "28"), "沙棠": ("16",), "牛傷": ("39",), "丹木1": ("15",),
    "天楄": ("37",), "帝屋": ("44",), "䔄草": ("43",), "條2": ("07",), "薰草": ("09",),
    "𦱌草": ("46",), "雞殼/羊桃": ("52", "53"),
    "蓇蓉": ("10",), "迷穀": ("02",), "彫棠": ("26",), "荀草": ("29",), "風條": ("33",),
    "帝休": ("41",),
    "无名木1": ("13",), "薲草": ("17",), "榮草": ("27",), "葶䔭": ("31",),
    "藷藇": ("32",), "栯木": ("42",), "梨": ("47",), "葪柏": ("48",),
    "芑": ("21",), "蘀": ("22",), "櫔木": ("23",), "植楮": ("24",), "亢木": ("45",),
}
ALIAS = {"天津省": "天津", "陜西省": "陝西", "黑龙江省": "黑龍江", "宁夏": "寧夏",
         "内蒙古": "內蒙古", "內蒙古": "內蒙古", "海南島": "海南", "雲南東南部分": "雲南",
         "寧夏回族自治區": "寧夏", "香港特區": "香港", "澳門特區": "澳門",
         "陕西省": "陝西", "陜西": "陝西"}


def to_wgs(x, y):
    lon = x / R * 180 / math.pi
    lat = (2 * math.atan(math.exp(y / R)) - math.pi / 2) * 180 / math.pi
    return round(lat, 5), round(lon, 5)


def norm_prov(p):
    p = (p or "").strip()
    if p in ALIAS:
        return ALIAS[p]
    for suf in ("省", "市"):
        if p.endswith(suf):
            return p[:-1]
    return p


def clean_title(t):
    for mark in ("（", "("):
        if mark in t:
            t = t.split(mark)[0]
    return t.strip()


def main(wmpath, masterpath):
    d = json.load(open(wmpath, encoding="utf-8"))
    qa = []
    Q = qa.append
    groups, points = [], []
    for o in d["operationalLayers"]:
        title = o["title"]
        pts = []
        for lay in o["featureCollection"]["layers"]:
            ld = lay.get("layerDefinition", {})
            if ld.get("name") != "Points":
                continue
            for f in lay["featureSet"]["features"]:
                lat, lon = to_wgs(f["geometry"]["x"], f["geometry"]["y"])
                pts.append((f["attributes"].get("title", ""), lat, lon))
        base = clean_title(title)
        if base.startswith("*") or not pts:
            groups.append(title)
            continue
        points.append((base, title, pts))

    Q(f"分組圖層 {len(groups)} 個：" + "；".join(groups))
    Q(f"植物圖層 {len(points)} 個，點位 {sum(len(p) for _,_,p in points)} 個（原始，未展開合併層）\n")

    master = list(csv.DictReader(open(masterpath, encoding="utf-8-sig")))
    M = {r["row_id"]: r for r in master}
    unknown = [b for b, _, _ in points if b not in LAYER2ID]
    if unknown:
        raise SystemExit(f"圖層名未對上：{unknown}")

    # 展開成 54 條記錄（合併層的點同時給兩個 row_id）
    rows = []
    for base, title, pts in points:
        for rid in LAYER2ID[base]:
            for prov, lat, lon in pts:
                rows.append(dict(layer=title, base=base, row_id=rid, province_raw=prov,
                                 province=norm_prov(prov), lat=lat, lon=lon))
    Q(f"展開為記錄級點位：{len(rows)} 行（合併層複製 "
      f"{len(rows) - sum(len(p) for _,_,p in points)} 行，皆為同一現代種，座標本就相同）\n")

    # 省份名稱變體
    variants = defaultdict(Counter)
    for r in rows:
        variants[r["province"]][r["province_raw"]] += 1
    odd = {k: dict(v) for k, v in variants.items() if len(v) > 1}
    Q("【1】省份寫法不統一（已統一但原始值保留在 province_raw）")
    for k, v in odd.items():
        Q(f"  {k} ← " + "、".join(f"{a}({b})" for a, b in v.items()))

    # 同一圖層內重複省份
    Q("\n【2】同一圖層內出現多次的省份（疑似多打或錯標）")
    dup = []
    for base, title, pts in points:
        c = Counter(norm_prov(p) for p, _, _ in pts)
        for k, v in c.items():
            if v > 1:
                dup.append((base, k, v, [x for x in pts if norm_prov(x[0]) == k]))
    for b, k, v, xy in dup:
        Q(f"  {b}：{k} 出現 {v} 次 → " + "；".join(f"({a:.2f},{o:.2f})" for _, a, o in xy))
    if not dup:
        Q("  無")

    # 座標離群：同一省在不同圖層的經緯度跨度
    Q("\n【3】同一省份座標跨度過大者（>2.5°，多為手工落點偏移）")
    byp = defaultdict(list)
    for r in rows:
        byp[r["province"]].append((r["base"], r["lat"], r["lon"]))
    for p, lst in sorted(byp.items()):
        la = [x[1] for x in lst]; lo = [x[2] for x in lst]
        if max(la) - min(la) > 2.5 or max(lo) - min(lo) > 2.5:
            worst = max(lst, key=lambda x: abs(x[1] - sum(la) / len(la)))
            Q(f"  {p}：lat {min(la):.2f}–{max(la):.2f}，lon {min(lo):.2f}–{max(lo):.2f}"
              f"（最偏：{worst[0]} {worst[1]:.2f},{worst[2]:.2f}）")

    # 寫點表
    out = Path(masterpath).parent / "shj_points_arcgis.csv"
    fields = ["row_id", "name_ancient", "name_modern", "jing", "wuxing_color", "text_color",
              "gold_match", "gold_efficacy_cat", "gold_usage", "province", "province_raw",
              "lat", "lon", "shj_body", "bencao_raw", "reviewer_note"]
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in sorted(rows, key=lambda x: x["row_id"]):
            m = M[r["row_id"]]
            w.writerow({"row_id": r["row_id"], "name_ancient": m["name_ancient"],
                        "name_modern": m["name_modern"], "jing": m["jing"],
                        "wuxing_color": m["wuxing_color"], "text_color": m["gold_color_norm"] or "未述色",
                        "gold_match": m["gold_match"], "gold_efficacy_cat": m["gold_efficacy_cat"],
                        "gold_usage": m["gold_usage"], "province": r["province"],
                        "province_raw": r["province_raw"], "lat": r["lat"], "lon": r["lon"],
                        "shj_body": m["shj_body"], "bencao_raw": m["bencao_raw"],
                        "reviewer_note": m["reviewer_note"]})

    # 回寫 master 的 province_list / province_n
    for r in master:
        ps = sorted({x["province"] for x in rows if x["row_id"] == r["row_id"]})
        r["province_list"] = "、".join(ps)
        r["province_n"] = str(len(ps))
    with open(masterpath, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(master[0].keys()))
        w.writeheader(); w.writerows(master)

    Q("\n【4】覆蓋概況")
    per = Counter(r["row_id"] for r in rows)
    Q(f"  點數最多：" + "、".join(f"{M[k]['name_ancient']}{v}" for k, v in per.most_common(5)))
    Q(f"  點數最少：" + "、".join(f"{M[k]['name_ancient']}{v}" for k, v in per.most_common()[-5:]))
    allp = {r["province"] for r in rows}
    Q(f"  涉及省級單元 {len(allp)} 個：" + "、".join(sorted(allp)))

    (Path(masterpath).parent / "point_qa.txt").write_text("\n".join(qa) + "\n", encoding="utf-8")
    print("\n".join(qa))
    print(f"\n已輸出 {out}（{len(rows)} 行）")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
