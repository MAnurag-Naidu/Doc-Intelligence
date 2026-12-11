"""
loinc.py - LOINC codes for every DI field (checked against LOINC 2.83, all ACTIVE).

LOINC[field_id] = (main_code, [alternative codes])
  main_code None = no single code (drug-dependent, or no LOINC code exists).
  Codes from LOINC (https://loinc.org), Copyright Regenstrief Institute, Inc.
"""

LOINC_VERSION = "2.83"

LOINC = {
    # --- cbc ---
    "hemoglobin": ("718-7", []),
    "wbc": ("6690-2", []),
    "neutrophils_pct": ("770-8", []),
    "neutrophils_abs": ("751-8", []),
    "lymphocytes_pct": ("736-9", []),
    "lymphocytes_abs": ("731-0", []),
    "platelets": ("777-3", []),
    "mcv": ("787-2", []),
    "hematocrit": ("4544-3", []),
    "rbc_count": ("789-8", []),
    "mch": ("785-6", []),
    "mchc": ("786-4", []),
    "rdw": ("788-0", []),
    "eosinophils_pct": ("713-8", []),
    "eosinophils_abs": ("711-2", []),
    "monocytes_pct": ("5905-5", []),
    "monocytes_abs": ("742-7", []),
    "basophils_pct": ("706-2", []),
    "basophils_abs": ("704-7", []),
    "reticulocyte_count": ("17849-1", []),
    "mpv": ("32623-1", []),
    # --- coagulation ---
    "pt": ("5902-2", []),
    "inr": ("6301-6", []),
    "aptt": ("14979-9", []),
    "fibrinogen": ("3255-7", []),
    "bleeding_time": ("11067-6", []),
    "clotting_time": ("3183-1", []),
    # --- blood_bank ---
    "blood_group": ("882-1", []),
    # --- inflammatory ---
    "esr": ("30341-2", []),
    "crp": ("1988-5", []),
    "hs_crp": ("30522-7", []),
    "fecal_calprotectin": ("38445-3", []),
    # --- iron ---
    "serum_iron": ("2498-4", []),
    "ferritin": ("2276-4", []),
    "tibc": ("2500-7", []),
    "uibc": ("2501-5", []),
    "tsat": ("2502-3", []),
    # --- vitamins_minerals ---
    "vitamin_b12": ("2132-9", []),
    "folate_serum": ("2284-8", []),
    "folate_rbc": ("2283-0", []),
    "vitamin_d_25oh": ("62292-8", []),
    "zinc": ("5763-8", []),
    "magnesium": ("19123-9", []),
    "calcium_total": ("17861-6", []),
    "calcium_ionized": ("1994-3", ["1995-0"]),
    # --- lft ---
    "bilirubin_total": ("1975-2", []),
    "bilirubin_direct": ("1968-7", []),
    "bilirubin_indirect": ("1971-1", []),
    "ast": ("1920-8", []),
    "alt": ("1742-6", []),
    "alp": ("6768-6", []),
    "ggt": ("2324-2", []),
    "albumin": ("1751-7", []),
    "total_protein": ("2885-2", []),
    "globulin": ("10834-0", []),
    "ag_ratio": ("1759-0", []),
    # --- liver_scores ---
    "apri": ("86465-2", []),
    "fib4": ("98488-0", []),
    # --- hepatitis_serology ---
    "hav_igm": ("13950-1", []),
    "hav_igg": ("20575-7", []),
    "hev_igm": ("14212-5", []),
    "hbsag": ("5196-1", []),
    "anti_hbc_total": ("16933-4", []),
    "anti_hbc_igm": ("24113-3", []),
    "anti_hbs": ("16935-9", ["10900-9"]),
    "hbeag": ("13954-3", []),
    "anti_hbe": ("13953-5", []),
    "hbv_dna": ("42595-9", []),
    "anti_hcv": ("16128-1", []),
    "hcv_rna": ("11011-4", []),
    # --- liver_autoimmune ---
    "ana": ("5048-4", ["8061-4"]),
    "asma": ("26971-2", []),
    "anti_lkm1": ("30535-9", []),
    "ama": ("51715-1", []),
    "serum_igg": ("2465-3", []),
    "ceruloplasmin": ("2064-4", []),
    "urine_copper_24h": ("5633-3", []),
    "alpha1_antitrypsin": ("1825-9", []),
    "ammonia": ("16362-6", []),
    # --- rft ---
    "creatinine": ("2160-0", []),
    "blood_urea": ("3091-6", []),
    "bun": ("3094-0", []),
    "egfr": ("98979-8", []),
    "uric_acid": ("3084-1", []),
    "phosphorus": ("2777-1", []),
    # --- electrolytes ---
    "sodium": ("2951-2", []),
    "potassium": ("2823-3", []),
    "chloride": ("2075-0", []),
    "bicarbonate": ("1963-8", []),
    # --- blood_glucose ---
    "glucose": ("2345-7", ["1558-6"]),
    "glucose_pp": ("1521-4", []),
    "hba1c": ("4548-4", []),
    "ogtt": ("72171-2", []),
    # --- lipid_profile ---
    "total_cholesterol": ("2093-3", []),
    "hdl": ("2085-9", []),
    "ldl": ("13457-7", []),
    "triglycerides": ("2571-8", []),
    "vldl": ("13458-5", []),
    "non_hdl_cholesterol": ("43396-1", []),
    "tc_hdl_ratio": ("9830-1", []),
    "ldl_hdl_ratio": ("11054-4", []),
    # --- thyroid ---
    "tsh": ("3016-3", []),
    "free_t4": ("3024-7", []),
    "free_t3": ("3051-0", []),
    "total_t4": ("3026-2", []),
    "total_t3": ("3053-6", []),
    # --- pancreas ---
    "amylase": ("1798-8", []),
    "lipase": ("3040-3", []),
    "fecal_elastase": ("25907-7", []),
    "igg4": ("2469-5", []),
    # --- celiac ---
    "ttg_iga": ("31017-7", []),
    "total_iga": ("2458-8", []),
    "ema_iga": ("10362-2", []),
    "dgp_igg": ("58710-5", []),
    "hla_dq2_dq8": ("4935-3", ["4947-8"]),
    # --- ibd_serology ---
    "asca_iga": ("31032-6", []),
    "asca_igg": ("6713-2", []),
    "panca": ("14278-6", []),
    # --- pretherapy_screening ---
    "igra": ("71773-6", []),
    "vzv_igg": ("15410-4", []),
    "ebv_serology": ("5157-3", ["5159-9"]),
    "cmv_igg": ("5124-3", []),
    "hiv_ag_ab": ("56888-1", []),
    # --- pharmacogenomics ---
    "tpmt_activity": ("21563-2", []),
    "tpmt_genotype": ("71356-0", []),
    "nudt15_genotype": ("93194-9", []),
    # --- drug_levels ---
    "tgn_6": ("32660-3", []),
    "mmp_6": ("32654-6", []),
    "drug_trough": (None, ["39803-2", "74117-3", "86898-4", "90805-3"]),
    "anti_drug_antibodies": (None, ["72623-2", "74116-5", "86899-2"]),
    # --- stomach ---
    "gastrin": ("2333-3", []),
    "pepsinogen_1": ("2736-7", []),
    "pepsinogen_2": ("2738-3", []),
    "pg_ratio": ("104248-0", []),
    "anti_parietal_cell_ab": ("56147-2", []),
    "anti_intrinsic_factor_ab": ("30530-0", []),
    # --- tumour_markers ---
    "cea": ("2039-6", []),
    "ca19_9": ("24108-3", []),
    "afp": ("1834-1", []),
    "chromogranin_a": ("9811-1", []),
    "urine_5hiaa": ("1695-6", []),
    # --- stool ---
    "stool_routine": (None, []),
    "stool_culture": ("625-4", []),
    "cdiff_toxin": ("34713-8", []),
    "fobt": ("2335-8", ["29771-3"]),
    # --- gi_infections ---
    "cdiff_gdh": ("57901-1", []),
    "cdiff_pcr": ("54067-4", []),
    "stool_ova_parasites": ("10704-5", []),
    "giardia_ag": ("6412-1", []),
    "cryptosporidium_ag": ("6371-9", []),
    "e_histolytica_ag": ("29905-7", []),
    "amoebic_serology": ("5150-8", []),
    "hpylori_stool_ag": ("17780-8", []),
    "hpylori_ubt": ("29891-9", []),
    "hpylori_igg": ("16126-5", []),
    "stool_gi_pcr_panel": ("82195-9", []),
    "cmv_pcr": ("72493-0", []),
    "widal": ("34372-3", ["34371-5"]),
    "typhidot": (None, []),
    # --- urinalysis ---
    "urinalysis": ("24356-8", []),
    "urine_colour": ("5778-6", []),
    "urine_appearance": ("5767-9", []),
    "urine_specific_gravity": ("5811-5", []),
    "urine_ph": ("5803-2", []),
    "urine_protein": ("20454-5", []),
    "urine_glucose": ("25428-4", []),
    "urine_ketones": ("2514-8", []),
    "urine_bilirubin": ("5770-3", []),
    "urine_urobilinogen": ("20405-7", []),
    "urine_blood": ("5794-3", []),
    "urine_nitrite": ("5802-4", []),
    "urine_leukocyte_esterase": ("5799-2", []),
    "urine_pus_cells": ("5821-4", []),
    "urine_rbc": ("13945-1", []),
    "urine_epithelial_cells": ("5787-7", []),
    "urine_casts": ("58436-7", []),
    "urine_crystals": ("5782-8", []),
    # --- ascitic_fluid ---
    "ascitic_albumin": ("1749-1", []),
    "ascitic_total_protein": ("2883-7", []),
    "saag": ("63549-0", []),
    "ascitic_cell_count": ("26468-9", []),
    "ascitic_neutrophils": ("26502-5", []),
    "ascitic_ada": ("49759-4", []),
    "ascitic_culture": ("619-7", []),
    "ascitic_cytology": ("55600-1", []),
    # --- breath_tests ---
    "lactose_breath_test": ("50584-2", []),
    "sibo_breath_test": ("74788-1", []),
}


def loinc_for(field_id):
    """Return (main_code, alternatives) for a field, or (None, []) if unknown."""
    return LOINC.get(field_id, (None, []))


def add_loinc(out):
    """Put loinc + loinc_alt right after the field id in every test, finding and
    unmapped row of a v1 response (unmapped rows: only those whose test is known)."""
    for key in ("tests", "findings", "unmapped"):
        items = out.get(key) or []
        for i, item in enumerate(items):
            id_key = "code" if "code" in item else ("field_id" if "field_id" in item else None)
            if id_key is None:
                continue
            main, alts = loinc_for(item.get(id_key))
            new = {}
            for k, v in item.items():
                new[k] = v
                if k == id_key:
                    new["loinc"] = main
                    new["loinc_alt"] = alts
            items[i] = new
    return out
