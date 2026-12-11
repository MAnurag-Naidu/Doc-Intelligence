"""
checks.py - consistency checks between values on the SAME report (group A rules).

They catch OCR / mapping mistakes. They NEVER change a value: each rule gives
  pass  - the numbers agree (within a tolerance, because labs round)
  warn  - they disagree -> a person should look at these fields
  info  - worth knowing, but a lab may legitimately differ (e.g. LDL formula)
and rules whose fields are not all on the report are skipped (counted only).

Input: di_fields (from build_di_fields, already in standard units) + the LabReport
(for the printed AST range and the patient's age). Rule numbers = the rules sheet.

Not implemented yet:
  14  implausible single value  - needs the Ranges sheet (bounds approved by a clinician)
  32  PT and INR together       - needs the control PT, which we don't capture yet
Clinical interpretation rules (33-38, 46, 51-58, 61-94) do not belong here.
"""
import math
import re

from src.postprocess import RANGE_RE, to_float

CA_MMOL_TO_MGDL = 4.008          # 1 mmol/L calcium = 4.008 mg/dL


def _close(found, expected, abs_tol, rel_tol=0.0):
    return abs(found - expected) <= max(abs_tol, rel_tol * abs(expected))


def _fmt(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".")


class _Checker:
    def __init__(self, values, report):
        self.v = values
        self.report = report
        self.results = []
        self.skipped = 0

    def has(self, *fields):
        return all(isinstance(self.v.get(f), (int, float)) for f in fields)

    def add(self, rule, name, fields, ok, message, level="warn"):
        self.results.append({
            "rule": rule, "name": name, "fields": list(fields),
            "status": "pass" if ok else level, "message": message,
        })

    def need(self, *fields):
        if self.has(*fields):
            return True
        self.skipped += 1
        return False

    # ---- helpers that need the report itself
    def ast_uln(self):
        """Upper limit of normal for AST, from the range printed on the report."""
        for t in self.report.tests:
            if t.field_id == "ast" and t.reference_range:
                m = RANGE_RE.search(t.reference_range)
                if m:
                    try:
                        return to_float(m.group(2))
                    except ValueError:
                        return None
        return None

    def age_years(self):
        m = re.search(r"\d+(\.\d+)?", self.report.age or "")
        return float(m.group()) if m else None


def run_checks(di_fields, report):
    values = {k: v for group in (di_fields or {}).values() for k, v in group.items()}
    c = _Checker(values, report)
    v = values

    # 1 Indirect bilirubin = Total - Direct
    if c.need("bilirubin_total", "bilirubin_direct", "bilirubin_indirect"):
        exp = v["bilirubin_total"] - v["bilirubin_direct"]
        c.add(1, "Indirect bilirubin consistency", ["bilirubin_total", "bilirubin_direct", "bilirubin_indirect"],
              _close(v["bilirubin_indirect"], exp, 0.15, 0.10),
              f"Indirect {_fmt(v['bilirubin_indirect'])} vs Total − Direct = {_fmt(exp)} mg/dL")

    # 2 Direct <= Total
    if c.need("bilirubin_total", "bilirubin_direct"):
        c.add(2, "Direct ≤ Total bilirubin", ["bilirubin_total", "bilirubin_direct"],
              v["bilirubin_direct"] <= v["bilirubin_total"] + 0.05,
              f"Direct {_fmt(v['bilirubin_direct'])} vs Total {_fmt(v['bilirubin_total'])} mg/dL")

    # 3 UIBC = TIBC - Iron
    if c.need("tibc", "serum_iron", "uibc"):
        exp = v["tibc"] - v["serum_iron"]
        c.add(3, "UIBC consistency", ["tibc", "serum_iron", "uibc"],
              _close(v["uibc"], exp, 15, 0.10),
              f"UIBC {_fmt(v['uibc'])} vs TIBC − Iron = {_fmt(exp)} µg/dL")

    # 4 Iron < TIBC
    if c.need("serum_iron", "tibc"):
        c.add(4, "Iron < TIBC", ["serum_iron", "tibc"], v["serum_iron"] < v["tibc"],
              f"Iron {_fmt(v['serum_iron'])} vs TIBC {_fmt(v['tibc'])} µg/dL")

    # 5 TSAT = Iron / TIBC x 100
    if c.need("serum_iron", "tibc", "tsat") and v["tibc"] > 0:
        exp = v["serum_iron"] / v["tibc"] * 100
        c.add(5, "Transferrin saturation consistency", ["serum_iron", "tibc", "tsat"],
              _close(v["tsat"], exp, 3), f"TSAT {_fmt(v['tsat'])}% vs Iron ÷ TIBC = {_fmt(exp)}%")

    # 6 BUN = Urea x 0.467
    if c.need("blood_urea", "bun"):
        exp = v["blood_urea"] * 0.467
        c.add(6, "BUN from urea", ["blood_urea", "bun"], _close(v["bun"], exp, 1, 0.10),
              f"BUN {_fmt(v['bun'])} vs Urea × 0.467 = {_fmt(exp)} mg/dL")

    # 7, 8, 27 Absolute counts = WBC x % / 100
    for rule, name, pct, ab in [
        (7, "Absolute neutrophil consistency", "neutrophils_pct", "neutrophils_abs"),
        (8, "Absolute lymphocyte consistency", "lymphocytes_pct", "lymphocytes_abs"),
        (27, "Absolute eosinophil consistency", "eosinophils_pct", "eosinophils_abs"),
        (27, "Absolute monocyte consistency", "monocytes_pct", "monocytes_abs"),
        (27, "Absolute basophil consistency", "basophils_pct", "basophils_abs"),
    ]:
        if c.need("wbc", pct, ab):
            exp = v["wbc"] * v[pct] / 100
            tol = 100 if rule in (7, 8) else 50
            c.add(rule, name, ["wbc", pct, ab], _close(v[ab], exp, tol, 0.10),
                  f"Absolute {_fmt(v[ab])} vs WBC × % = {_fmt(exp)} /µL")

    # 9 Albumin < Total protein
    if c.need("albumin", "total_protein"):
        c.add(9, "Albumin < Total protein", ["albumin", "total_protein"], v["albumin"] < v["total_protein"],
              f"Albumin {_fmt(v['albumin'])} vs Total protein {_fmt(v['total_protein'])} g/dL")

    # 10 Hct ~ 3 x Hb (rough)
    if c.need("hemoglobin", "hematocrit"):
        exp = 3 * v["hemoglobin"]
        c.add(10, "Hematocrit ≈ 3 × Hemoglobin", ["hemoglobin", "hematocrit"],
              _close(v["hematocrit"], exp, 0, 0.15),
              f"Hct {_fmt(v['hematocrit'])}% vs 3 × Hb = {_fmt(exp)}% (rough check, ±15%)")

    # 11 MCHC from Hb / Hct should be 28-38
    if c.need("hemoglobin", "hematocrit") and v["hematocrit"] > 0:
        mchc = v["hemoglobin"] / v["hematocrit"] * 100
        c.add(11, "MCHC plausibility", ["hemoglobin", "hematocrit"], 28 <= mchc <= 38,
              f"Hb ÷ Hct × 100 = {_fmt(mchc)} g/dL (plausible 28–38)")

    # 12 Differential vs WBC
    if c.need("wbc", "neutrophils_pct", "lymphocytes_pct", "neutrophils_abs", "lymphocytes_abs"):
        problems = []
        if v["neutrophils_pct"] + v["lymphocytes_pct"] > 101:
            problems.append(f"N% + L% = {_fmt(v['neutrophils_pct'] + v['lymphocytes_pct'])}")
        if v["neutrophils_abs"] > v["wbc"]:
            problems.append("ANC > WBC")
        if v["lymphocytes_abs"] > v["wbc"]:
            problems.append("ALC > WBC")
        if v["neutrophils_abs"] + v["lymphocytes_abs"] > v["wbc"] * 1.01:
            problems.append("ANC + ALC > WBC")
        c.add(12, "Differential vs WBC", ["wbc", "neutrophils_pct", "lymphocytes_pct", "neutrophils_abs", "lymphocytes_abs"],
              not problems, "; ".join(problems) or "N% + L% ≤ 100 and absolute counts ≤ WBC")

    # 13 Globulin (TP - Alb) roughly 1.5-5
    if c.need("total_protein", "albumin"):
        glob = v["total_protein"] - v["albumin"]
        c.add(13, "Globulin plausibility", ["total_protein", "albumin"], 1.5 <= glob <= 5,
              f"Total protein − Albumin = {_fmt(glob)} g/dL (plausible 1.5–5)")

    # 15 Globulin = TP - Alb ; A/G = Alb / Glob
    if c.need("total_protein", "albumin", "globulin"):
        exp = v["total_protein"] - v["albumin"]
        c.add(15, "Globulin consistency", ["total_protein", "albumin", "globulin"],
              _close(v["globulin"], exp, 0.15), f"Globulin {_fmt(v['globulin'])} vs TP − Alb = {_fmt(exp)} g/dL")
    if c.need("albumin", "ag_ratio") and (c.has("globulin") or c.has("total_protein")):
        glob = v["globulin"] if c.has("globulin") else v["total_protein"] - v["albumin"]
        if glob > 0:
            exp = v["albumin"] / glob
            c.add(15, "A/G ratio consistency", ["albumin", "globulin", "ag_ratio"],
                  _close(v["ag_ratio"], exp, 0.1, 0.10), f"A/G {_fmt(v['ag_ratio'])} vs Alb ÷ Glob = {_fmt(exp)}")

    # 16 APRI = (AST / ULN) / platelets(10^9/L) x 100  (ULN from the printed AST range)
    if c.need("ast", "platelets", "apri"):
        uln = c.ast_uln()
        if uln and v["platelets"] > 0:
            exp = (v["ast"] / uln) / (v["platelets"] / 1000) * 100
            c.add(16, "APRI calculation", ["ast", "platelets", "apri"], _close(v["apri"], exp, 0.05, 0.10),
                  f"APRI {_fmt(v['apri'])} vs calculated {_fmt(exp)} (AST ULN {_fmt(uln)} from report)")
        else:
            c.skipped += 1

    # 17 FIB-4 = Age x AST / (platelets(10^9/L) x sqrt(ALT))
    if c.need("ast", "alt", "platelets", "fib4"):
        age = c.age_years()
        if age and v["platelets"] > 0 and v["alt"] > 0:
            exp = age * v["ast"] / ((v["platelets"] / 1000) * math.sqrt(v["alt"]))
            c.add(17, "FIB-4 calculation", ["ast", "alt", "platelets", "fib4"], _close(v["fib4"], exp, 0.05, 0.10),
                  f"FIB-4 {_fmt(v['fib4'])} vs calculated {_fmt(exp)} (age {_fmt(age)} from report)")
        else:
            c.skipped += 1

    # 18 SAAG = Serum albumin - Ascitic albumin
    if c.need("albumin", "ascitic_albumin", "saag"):
        exp = v["albumin"] - v["ascitic_albumin"]
        c.add(18, "SAAG calculation", ["albumin", "ascitic_albumin", "saag"], _close(v["saag"], exp, 0.15),
              f"SAAG {_fmt(v['saag'])} vs Serum − Ascitic albumin = {_fmt(exp)} g/dL")

    # 20 Pepsinogen I/II ratio
    if c.need("pepsinogen_1", "pepsinogen_2", "pg_ratio") and v["pepsinogen_2"] > 0:
        exp = v["pepsinogen_1"] / v["pepsinogen_2"]
        c.add(20, "Pepsinogen I/II ratio", ["pepsinogen_1", "pepsinogen_2", "pg_ratio"],
              _close(v["pg_ratio"], exp, 0.1, 0.10), f"Ratio {_fmt(v['pg_ratio'])} vs PG I ÷ PG II = {_fmt(exp)}")

    # 21 Friedewald LDL (only TG < 400) - info: many labs measure LDL directly or use another formula
    if c.need("total_cholesterol", "hdl", "triglycerides", "ldl") and v["triglycerides"] < 400:
        exp = v["total_cholesterol"] - v["hdl"] - v["triglycerides"] / 5
        c.add(21, "Calculated LDL (Friedewald)", ["total_cholesterol", "hdl", "triglycerides", "ldl"],
              _close(v["ldl"], exp, 5, 0.10),
              f"LDL {_fmt(v['ldl'])} vs TC − HDL − TG÷5 = {_fmt(exp)} mg/dL (lab may use direct LDL or another formula)",
              level="info")

    # 22 Full differential adds to 100
    diff = ["neutrophils_pct", "lymphocytes_pct", "eosinophils_pct", "monocytes_pct", "basophils_pct"]
    if c.need(*diff):
        total = sum(v[f] for f in diff)
        c.add(22, "Full differential adds to 100", diff, abs(total - 100) <= 2,
              f"Five percentages add to {_fmt(total)} (expected 100 ± 2)")

    # 23 VLDL ~ TG / 5 (only TG < 400)
    if c.need("triglycerides", "vldl") and v["triglycerides"] < 400:
        exp = v["triglycerides"] / 5
        c.add(23, "VLDL from triglycerides", ["triglycerides", "vldl"], _close(v["vldl"], exp, 3, 0.10),
              f"VLDL {_fmt(v['vldl'])} vs TG ÷ 5 = {_fmt(exp)} mg/dL", level="info")

    # 24 Non-HDL = TC - HDL
    if c.need("total_cholesterol", "hdl", "non_hdl_cholesterol"):
        exp = v["total_cholesterol"] - v["hdl"]
        c.add(24, "Non-HDL cholesterol", ["total_cholesterol", "hdl", "non_hdl_cholesterol"],
              _close(v["non_hdl_cholesterol"], exp, 3, 0.03),
              f"Non-HDL {_fmt(v['non_hdl_cholesterol'])} vs TC − HDL = {_fmt(exp)} mg/dL")

    # 25 Lipid ratios
    if c.need("total_cholesterol", "hdl", "tc_hdl_ratio") and v["hdl"] > 0:
        exp = v["total_cholesterol"] / v["hdl"]
        c.add(25, "TC/HDL ratio", ["total_cholesterol", "hdl", "tc_hdl_ratio"], _close(v["tc_hdl_ratio"], exp, 0.1, 0.05),
              f"TC/HDL {_fmt(v['tc_hdl_ratio'])} vs {_fmt(exp)}")
    if c.need("ldl", "hdl", "ldl_hdl_ratio") and v["hdl"] > 0:
        exp = v["ldl"] / v["hdl"]
        c.add(25, "LDL/HDL ratio", ["ldl", "hdl", "ldl_hdl_ratio"], _close(v["ldl_hdl_ratio"], exp, 0.1, 0.05),
              f"LDL/HDL {_fmt(v['ldl_hdl_ratio'])} vs {_fmt(exp)}")

    # 26 RBC indices
    if c.need("hematocrit", "rbc_count", "mcv") and v["rbc_count"] > 0:
        exp = v["hematocrit"] / v["rbc_count"] * 10
        c.add(26, "MCV consistency", ["hematocrit", "rbc_count", "mcv"], _close(v["mcv"], exp, 2, 0.05),
              f"MCV {_fmt(v['mcv'])} vs Hct ÷ RBC × 10 = {_fmt(exp)} fL")
    if c.need("hemoglobin", "rbc_count", "mch") and v["rbc_count"] > 0:
        exp = v["hemoglobin"] / v["rbc_count"] * 10
        c.add(26, "MCH consistency", ["hemoglobin", "rbc_count", "mch"], _close(v["mch"], exp, 1, 0.05),
              f"MCH {_fmt(v['mch'])} vs Hb ÷ RBC × 10 = {_fmt(exp)} pg")
    if c.need("mch", "mcv", "mchc") and v["mcv"] > 0:
        exp = v["mch"] / v["mcv"] * 100
        c.add(26, "MCHC consistency", ["mch", "mcv", "mchc"], _close(v["mchc"], exp, 1, 0.05),
              f"MCHC {_fmt(v['mchc'])} vs MCH ÷ MCV × 100 = {_fmt(exp)} g/dL")

    # 28 Absolute reticulocytes (no field for it - shown as info only)
    if c.need("reticulocyte_count", "rbc_count"):
        absr = v["reticulocyte_count"] / 100 * v["rbc_count"] * 1_000_000
        c.add(28, "Absolute reticulocyte count", ["reticulocyte_count", "rbc_count"], False,
              f"Calculated absolute reticulocytes ≈ {_fmt(absr)} /µL (not printed, for information)", level="info")

    # 29 Anion gap plausibility
    if c.need("sodium", "chloride", "bicarbonate"):
        gap = v["sodium"] - (v["chloride"] + v["bicarbonate"])
        c.add(29, "Anion gap plausibility", ["sodium", "chloride", "bicarbonate"], 3 <= gap <= 20,
              f"Na − (Cl + HCO3) = {_fmt(gap)} mEq/L (plausible 3–20)")

    # 30 Ionized < total calcium (same unit)
    if c.need("calcium_ionized", "calcium_total"):
        ion = v["calcium_ionized"] * CA_MMOL_TO_MGDL
        c.add(30, "Ionized < total calcium", ["calcium_ionized", "calcium_total"], ion < v["calcium_total"],
              f"Ionized {_fmt(ion)} mg/dL vs total {_fmt(v['calcium_total'])} mg/dL")

    # 31 Ascitic PMN <= cell count
    if c.need("ascitic_neutrophils", "ascitic_cell_count"):
        c.add(31, "Ascitic neutrophils ≤ cell count", ["ascitic_neutrophils", "ascitic_cell_count"],
              v["ascitic_neutrophils"] <= v["ascitic_cell_count"],
              f"PMN {_fmt(v['ascitic_neutrophils'])} vs total cells {_fmt(v['ascitic_cell_count'])} /µL")

    summary = {"pass": 0, "warn": 0, "info": 0, "skipped": c.skipped}
    for r in c.results:
        summary[r["status"]] += 1
    return {"summary": summary, "results": c.results}
