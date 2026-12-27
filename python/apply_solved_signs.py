#!/usr/bin/env python3
"""
Converts exact 3D-solved skeleton poses (database/solved_poses.json)
into clean, Sambhav Avatar-grade incremental keyframes with strict 1-hand vs
2-hand discipline and smooth return to defaultPose.

Outputs:
  - database/custom_signs.json
  - database/custom_signs.sql
  - assets/js/animations-fallback.js
"""
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOLVED_JSON = ROOT / "database" / "solved_poses.json"
SEED_JSON = ROOT / "database" / "seed_dictionary.json"
CUSTOM_JSON = ROOT / "database" / "custom_signs.json"
CUSTOM_SQL = ROOT / "database" / "custom_signs.sql"
FALLBACK_JS = ROOT / "assets" / "js" / "animations-fallback.js"

PI = math.pi
DEF = {
    "mixamorigNeck": {"x": round(PI / 12, 4)},
    "mixamorigHead": {"x": 0.0, "y": 0.0, "z": 0.0},
    "mixamorigLeftArm": {"x": 0.0, "y": 0.0, "z": round(-PI / 3, 4)},
    "mixamorigLeftForeArm": {"x": 0.0, "y": round(-PI / 1.5, 4), "z": 0.0},
    "mixamorigLeftHand": {"x": 0.0, "y": 0.0, "z": 0.0},
    "mixamorigRightArm": {"x": 0.0, "y": 0.0, "z": round(PI / 3, 4)},
    "mixamorigRightForeArm": {"x": 0.0, "y": round(PI / 1.5, 4), "z": 0.0},
    "mixamorigRightHand": {"x": 0.0, "y": 0.0, "z": 0.0},
}


def side_pose(side: str, p: dict, extra: dict = None) -> dict:
    d = {
        f"mixamorig{side}Arm": {"x": p["arm"][0], "y": p["arm"][1], "z": p["arm"][2]},
        f"mixamorig{side}ForeArm": {"x": p["fore"][0], "y": p["fore"][1], "z": p["fore"][2]},
        f"mixamorig{side}Hand": {"x": p["hand"][0], "y": p["hand"][1], "z": p["hand"][2]},
    }
    if extra:
        d.update(extra)
    return d


def finger_curl(side: str, fingers, amount=1.48):
    sign = -1.0 if side == "Left" else 1.0
    out = {}
    for f in fingers:
        out[f"mixamorig{side}Hand{f}1"] = {"z": round(sign * amount, 4)}
        out[f"mixamorig{side}Hand{f}2"] = {"z": round(sign * amount, 4)}
        out[f"mixamorig{side}Hand{f}3"] = {"z": round(sign * amount * 0.85, 4)}
    return out


def fist(side: str):
    d = finger_curl(side, ["Index", "Middle", "Ring", "Pinky"], 1.48)
    sign = -1.0 if side == "Left" else 1.0
    d[f"mixamorig{side}HandThumb1"] = {"y": round(sign * 0.65, 4)}
    d[f"mixamorig{side}HandThumb2"] = {"y": round(-sign * 0.45, 4)}
    return d


def merge(*dicts):
    out = {}
    for d in dicts:
        out.update(d)
    return out


def build_steps(pose_dicts):
    all_keys = {}
    for p in pose_dicts:
        for b, axes in p.items():
            all_keys.setdefault(b, set()).update(axes.keys())

    def full_state(partial):
        st = {}
        for b, axes in all_keys.items():
            st[b] = {}
            for ax in axes:
                if b in partial and ax in partial[b]:
                    st[b][ax] = partial[b][ax]
                elif b in DEF and ax in DEF[b]:
                    st[b][ax] = DEF[b][ax]
                else:
                    st[b][ax] = 0.0
        return st

    seq = [full_state(p) for p in pose_dicts] + [full_state({})]
    prev = full_state({})
    steps = []
    for curr in seq:
        step = []
        for b in sorted(all_keys.keys()):
            for ax in sorted(all_keys[b]):
                pv, cv = prev[b][ax], curr[b][ax]
                if abs(cv - pv) < 0.01:
                    continue
                step.append([b, "rotation", ax, round(cv, 4), "+" if cv >= pv else "-"])
        if step:
            steps.append(step)
        prev = curr
    return steps


def sql_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")


def main():
    S = json.loads(SOLVED_JSON.read_text(encoding="utf-8"))
    pinch_r = S["pinch_R"]
    thumbs_up_r = S["thumbs_up_R"]

    signs = {}

    # 1. NAMASTE — 3D-solved flat touching palms (zero gap!), fingers straight UP, gentle bow!
    nam = merge(
        side_pose("Right", S["namaste_R"]),
        side_pose("Left", S["namaste_L"]),
        {"mixamorigNeck": {"x": 0.34}, "mixamorigHead": {"x": 0.12}},
    )
    signs["NAMASTE"] = ("WORD", "Both palms pressed flush together vertically at chest with fingers straight up (3D-solved, 2-hand).", build_steps([nam, nam]))

    # 2. THANK YOU — 1-hand RIGHT: flat fingertips under chin -> flat palm-UP at chest + polite head bow!
    polite_bow = {"mixamorigNeck": {"x": 0.36}, "mixamorigHead": {"x": 0.18}}
    signs["THANK YOU"] = ("PHRASE", "Right flat hand from chin forward/down to flat palm-up with polite bow (video-matched, 1-hand).", build_steps([
        side_pose("Right", S["ty1_R"]),
        side_pose("Right", S["ty2_R"], polite_bow),
    ]))

    # 3. FOOD — 1-hand RIGHT: relaxed open -> tight sand-O pointing to lips twice (zero clipping)!
    sand_o_r = S["sand_O_R"]
    signs["FOOD"] = ("WORD", "Right hand forms tight O (picking sand) facing eyes/mouth twice (1-hand).", build_steps([
        side_pose("Right", S["food0_R"]),
        side_pose("Right", S["food1_R"], sand_o_r),
        side_pose("Right", S["food2_R"], sand_o_r),
        side_pose("Right", S["food1_R"], sand_o_r),
        side_pose("Right", S["food2_R"], sand_o_r),
    ]))

    # 4. SORRY — 1-hand RIGHT: keep exact existing hand movement untouched + empathetic downward head/neck bow!
    rf = fist("Right")
    bow = {"mixamorigNeck": {"x": 0.42}, "mixamorigHead": {"x": 0.28, "z": 0.10}}
    signs["SORRY"] = ("WORD", "Right fist circling gently on chest with empathetic downward head bow (3D-solved, 1-hand).", build_steps([
        side_pose("Right", S["sorry1_R"], merge(rf, bow)),
        side_pose("Right", S["sorry2_R"], merge(rf, bow)),
        side_pose("Right", S["sorry3_R"], merge(rf, bow)),
        side_pose("Right", S["sorry1_R"], merge(rf, bow)),
    ]))

    # 5. WELCOME — 1-hand RIGHT: outward palm-UP toward sky -> sweeps IN to solar plexus + polite bow!
    signs["WELCOME"] = ("WORD", "Right palm faces sky sweeping from outward inward to solar plexus with polite bow (1-hand).", build_steps([
        side_pose("Right", S["wel1_R"]),
        side_pose("Right", S["wel2_R"], polite_bow),
    ]))

    # 6. GOOD MORNING — 1-hand RIGHT: upright thumbs-up -> tight sand-O at stomach -> opens wide at neck!
    spread_r = S["spread_R"]
    signs["GOOD MORNING"] = ("PHRASE", "Right upright thumbs-up GOOD, tight sand-O at stomach rising and opening wide at neck (1-hand).", build_steps([
        side_pose("Right", S["gm1_R"], thumbs_up_r),
        side_pose("Right", S["gm2_R"], sand_o_r),
        side_pose("Right", S["gm3_R"], spread_r),
    ]))

    # 7. GOOD AFTERNOON — 1-hand RIGHT: upright thumbs-up -> tight sand-O above hair -> opens completely wide above hair!
    signs["GOOD AFTERNOON"] = ("PHRASE", "Right upright thumbs-up GOOD, tight sand-O above hair opening completely wide overhead (1-hand).", build_steps([
        side_pose("Right", S["ga1_R"], thumbs_up_r),
        side_pose("Right", S["ga2_R"], sand_o_r),
        side_pose("Right", S["ga3_R"], spread_r),
    ]))

    # 8. HELLO — 1-hand RIGHT: flat sword-blade salute with PALM FACING GROUND sweeping outward!
    signs["HELLO"] = ("WORD", "Right flat salute with palm facing ground sweeping from forehead outward (1-hand).", build_steps([
        side_pose("Right", S["hello1_R"]),
        side_pose("Right", S["hello2_R"]),
    ]))

    # 9. BYE — 1-hand RIGHT: raised open palm waving cleanly side-to-side!
    signs["BYE"] = ("WORD", "Right open palm waving left to right (3D-solved, 1-hand).", build_steps([
        side_pose("Right", S["bye1_R"]),
        side_pose("Right", S["bye2_R"]),
        side_pose("Right", S["bye1_R"]),
        side_pose("Right", S["bye2_R"]),
    ]))

    # 10. WANT — 2-hand symmetric (untouched)
    w_curl_r = finger_curl("Right", ["Index", "Middle", "Ring", "Pinky"], 0.42)
    w_curl_l = finger_curl("Left", ["Index", "Middle", "Ring", "Pinky"], 0.42)
    signs["WANT"] = ("WORD", "Both open palms facing upward pulling inward (3D-solved, 2-hand).", build_steps([
        merge(side_pose("Right", S["want1_R"]), side_pose("Left", S["want1_L"])),
        merge(side_pose("Right", S["want2_R"], w_curl_r), side_pose("Left", S["want2_L"], w_curl_l)),
    ]))

    # 11. I — 2-hand ISL (untouched)
    l_idx = finger_curl("Left", ["Middle", "Ring", "Pinky"], 1.48)
    l_idx["mixamorigLeftHandThumb1"] = {"y": -0.6}
    r_idx = finger_curl("Right", ["Middle", "Ring", "Pinky"], 1.48)
    r_idx["mixamorigRightHandThumb1"] = {"y": 0.6}
    signs["I"] = ("WORD", "Index fingers meeting in front of chest (3D-solved, 2-hand ISL).", build_steps([
        merge(side_pose("Left", S["i_L"], l_idx), side_pose("Right", S["i_R"], r_idx)),
        merge(side_pose("Left", S["i_L"], l_idx), side_pose("Right", S["i_R"], r_idx)),
    ]))

    # 12. TIME — zero-clipping override (untouched)
    if "time_L" in S:
        l_fist = fist("Left")
        r_ptr = finger_curl("Right", ["Middle", "Ring", "Pinky"], 1.52)
        r_ptr["mixamorigRightHandThumb1"] = {"y": 0.65}
        r_ptr["mixamorigRightHandThumb2"] = {"y": -0.45}
        signs["TIME"] = ("WORD", "Left horizontal boxing fist, Right index finger tapping exact watch spot (no clipping).", build_steps([
            merge(side_pose("Left", S["time_L"], l_fist), side_pose("Right", S["time_R1"], r_ptr)),
            merge(side_pose("Left", S["time_L"], l_fist), side_pose("Right", S["time_R2"], r_ptr)),
            merge(side_pose("Left", S["time_L"], l_fist), side_pose("Right", S["time_R1"], r_ptr)),
            merge(side_pose("Left", S["time_L"], l_fist), side_pose("Right", S["time_R2"], r_ptr)),
        ]))

    # 13. YES — clean head nod DOWN twice (video-matched)
    nod_dn = {"mixamorigNeck": {"x": 0.46}, "mixamorigHead": {"x": 0.28}}
    nod_up = {"mixamorigNeck": {"x": round(PI / 12, 4)}, "mixamorigHead": {"x": 0.0}}
    signs["YES"] = ("WORD", "Natural double head nod downward (video-matched).", build_steps([
        nod_dn, nod_up, nod_dn,
    ]))

    # 14. NO — clean head shake LEFT -> RIGHT -> LEFT -> RIGHT (video-matched)
    shk_l = {"mixamorigNeck": {"y": 0.36}, "mixamorigHead": {"y": 0.36}}
    shk_r = {"mixamorigNeck": {"y": -0.36}, "mixamorigHead": {"y": -0.36}}
    signs["NO"] = ("WORD", "Natural head shake left-right-left-right (video-matched).", build_steps([
        shk_l, shk_r, shk_l, shk_r,
    ]))

    # 15. DONT — 1-hand RIGHT: 5 spread fingers at chest wagging sideways <-> palm-forward (video-matched)
    signs["DONT"] = ("WORD", "Right spread open hand at chest wagging sideways and forward (video-matched, 1-hand).", build_steps([
        side_pose("Right", S["dont1_R"], spread_r),
        side_pose("Right", S["dont2_R"], spread_r),
        side_pose("Right", S["dont1_R"], spread_r),
        side_pose("Right", S["dont2_R"], spread_r),
    ]))

    # 16. UNDERSTAND — 1-hand RIGHT: right temple tight fist -> pops INDEX FINGER straight UP (video-matched)
    idx_pop_r = S["index_pop_R"]
    signs["UNDERSTAND"] = ("WORD", "Right hand at right temple closes into a fist then pops index finger up (video-matched, 1-hand).", build_steps([
        side_pose("Right", S["und1_R"], rf),
        side_pose("Right", S["und1_R"], idx_pop_r),
        side_pose("Right", S["und1_R"], idx_pop_r),
    ]))

    # 17. DONT UNDERSTAND — combined phrase: DONT spread-palm wag -> UNDERSTAND temple fist + index pop!
    signs["DONT UNDERSTAND"] = ("PHRASE", "Right spread-palm wag (DON'T) followed by temple fist-to-index pop (UNDERSTAND) (video-matched).", build_steps([
        side_pose("Right", S["dont1_R"], spread_r),
        side_pose("Right", S["dont2_R"], spread_r),
        side_pose("Right", S["dont1_R"], spread_r),
        side_pose("Right", S["und1_R"], rf),
        side_pose("Right", S["und1_R"], idx_pop_r),
        side_pose("Right", S["und1_R"], idx_pop_r),
    ]))

    # 18. ARE YOU FINE (renamed from HOW ARE YOU) — 2-hand symmetric (untouched)
    thumbs_up_l = S["thumbs_up_L"]
    signs["ARE YOU FINE"] = ("PHRASE", "Both flat hands slide down chest then open forward into upright double thumbs-up (video-matched, 2-hand).", build_steps([
        merge(side_pose("Right", S["hay1_R"]), side_pose("Left", S["hay1_L"])),
        merge(side_pose("Right", S["hay2_R"]), side_pose("Left", S["hay2_L"])),
        merge(side_pose("Right", S["hay3_R"], thumbs_up_r), side_pose("Left", S["hay3_L"], thumbs_up_l)),
        merge(side_pose("Right", S["hay3_R"], thumbs_up_r), side_pose("Left", S["hay3_L"], thumbs_up_l)),
    ]))

    # --- 9 UNIQUE NEW SIGNS FROM DICTAVATAR (zero duplicates; skipped my_name_is==understand & help==what_is_your_name) ---
    idx_r = S["idx_R"]
    two_r = S["two_R"]

    # 19. GOOD — 1-hand RIGHT: upright thumbs-up (reuses verified gm1_R)
    signs["GOOD"] = ("WORD", "Right upright thumbs-up at chest (video-matched, 1-hand).", build_steps([
        side_pose("Right", S["gm1_R"], thumbs_up_r),
        side_pose("Right", S["gm1_R"], thumbs_up_r),
    ]))

    # 20. BAD — 1-hand RIGHT: salt-pinch tips visible to screen -> sprinkles/throws down opening wide
    bad_tilt = {"mixamorigNeck": {"x": 0.34}, "mixamorigHead": {"x": 0.16}}
    signs["BAD"] = ("WORD", "Right hand forms salt-pinch (tips visible to screen) then sprinkles/throws down toward ground opening wide (1-hand).", build_steps([
        side_pose("Right", S["bad1_R"], sand_o_r),
        side_pose("Right", S["bad2_R"], merge(spread_r, bad_tilt)),
    ]))

    # 21. ME — 1-hand RIGHT: index finger pointing straight IN at center chest
    signs["ME"] = ("WORD", "Right index finger pointing cleanly at center chest (video-matched, 1-hand).", build_steps([
        side_pose("Right", S["me_R"], idx_r),
        side_pose("Right", S["me_R"], idx_r),
    ]))

    # 22. GO — 1-hand RIGHT: palm facing body near chest -> cricket-bat swing outward
    signs["GO"] = ("WORD", "Right hand starts palm-to-body then swings outward like a cricket bat (1-hand).", build_steps([
        side_pose("Right", S["go1_R"]),
        side_pose("Right", S["go2_R"]),
    ]))

    # 23. WAIT — 1-hand RIGHT only (left hand IDLE): straight knife-edge hand, palm strictly facing Megan's LEFT (+X), thumb UP, zero curl
    signs["WAIT"] = ("WORD", "Right hand straight like holding a knife (zero curl), palm facing her left side (+X), thumb up, subtle vertical pulse (left idle).", build_steps([
        side_pose("Right", S["wait1_R"]),
        side_pose("Right", S["wait2_R"]),
        side_pose("Right", S["wait1_R"]),
        side_pose("Right", S["wait2_R"]),
    ]))

    # 24. WRONG — 1-hand RIGHT only (left hand IDLE): index finger upright, other fingers + thumb curled, drawing crisp 'X'
    idx_thumb_r = S["idx_thumb_R"]
    signs["WRONG"] = ("WORD", "Right hand steady with index finger up (other fingers and thumb curled) drawing an 'X' in the air (left idle).", build_steps([
        side_pose("Right", S["wx1_R"], idx_thumb_r),
        side_pose("Right", S["wx2_R"], idx_thumb_r),
        side_pose("Right", S["wx3_R"], idx_thumb_r),
        side_pose("Right", S["wx4_R"], idx_thumb_r),
    ]))

    # 24b. CORRECT — 1-hand RIGHT only (left hand IDLE): same hand shape as WRONG drawing a crisp tick/checkmark (✓)
    signs["CORRECT"] = ("WORD", "Right hand with index finger up (other fingers and thumb curled, same as WRONG) drawing a checkmark/tick in the air (left idle).", build_steps([
        side_pose("Right", S["ck1_R"], idx_thumb_r),
        side_pose("Right", S["ck2_R"], idx_thumb_r),
        side_pose("Right", S["ck3_R"], idx_thumb_r),
    ]))

    # 25. HOSPITAL — 1-hand RIGHT: index+middle drawing crisp 'X' cross on left shoulder (idle left arm lowered clear!)
    low_l = side_pose("Left", S["hosp_low_L"])
    signs["HOSPITAL"] = ("WORD", "Right index and middle fingers draw an 'X' cross on left shoulder with idle left arm lowered clear (zero clipping).", build_steps([
        merge(side_pose("Right", S["hx1_R"], two_r), low_l),
        merge(side_pose("Right", S["hx2_R"], two_r), low_l),
        merge(side_pose("Right", S["hx3_R"], two_r), low_l),
        merge(side_pose("Right", S["hx4_R"], two_r), low_l),
    ]))

    # 26. I AM GOING TO SCHOOL — open book / prayer palms -> point ME (AM/I) -> GO cricket-bat swing outward
    book_pose = merge(side_pose("Right", S["book_R"]), side_pose("Left", S["book_L"]))
    signs["I AM GOING TO SCHOOL"] = ("PHRASE", "Hands open like a book/prayer palms facing face (SCHOOL), point ME (I AM), cricket-bat swing GO.", build_steps([
        book_pose,
        book_pose,
        side_pose("Right", S["me_R"], idx_r),
        side_pose("Right", S["go1_R"]),
        side_pose("Right", S["go2_R"]),
    ]))

    # 27. WHAT IS YOUR NAME — point YOUR -> bottle-hold sweep left-to-right -> exact same WHAT swirl (palm to sky, tips to screen)
    c_hold_r = S["c_hold_R"]
    signs["WHAT IS YOUR NAME"] = ("PHRASE", "Point YOUR, bottle-hold sweep left-to-right (NAME), then exact WHAT swirl (palm facing sky, tips toward screen).", build_steps([
        side_pose("Right", S["your_R"], idx_r),
        side_pose("Right", S["nm1_R"], c_hold_r),
        side_pose("Right", S["nm2_R"], c_hold_r),
        side_pose("Right", S["what_swL_R"], spread_r),
        side_pose("Right", S["what_swR_R"], spread_r),
        side_pose("Right", S["what_swL_R"], spread_r),
        side_pose("Right", S["what_swR_R"], spread_r),
    ]))

    # 28. WHAT — standalone word: open hand flat with PALM facing sky, tips straight toward screen, swirling LEFT <-> RIGHT
    signs["WHAT"] = ("WORD", "Open right hand flat with palm facing sky and tips straight toward screen swirling left-right-left-right.", build_steps([
        side_pose("Right", S["what_swL_R"], spread_r),
        side_pose("Right", S["what_swR_R"], spread_r),
        side_pose("Right", S["what_swL_R"], spread_r),
        side_pose("Right", S["what_swR_R"], spread_r),
    ]))

    # 29. HOW — matched to how_ reference.mp4 (starts curling immediately on frame 1 -> mid roll -> wide-spaced back-facing flip)
    hc1 = merge(S["how_curl1_R"], S["how_curl1_L"])
    hc2 = merge(S["how_curl2_R"], S["how_curl2_L"])
    signs["HOW"] = ("WORD", "Both hands start curling immediately (pinky/ring/middle) while rolling outward to backs facing viewer (matched to how_ reference.mp4, 2-hand).", build_steps([
        merge(side_pose("Right", S["how1_R"]), side_pose("Left", S["how1_L"]), hc1),
        merge(side_pose("Right", S["how2_R"]), side_pose("Left", S["how2_L"]), hc2),
        merge(side_pose("Right", S["how3_R"]), side_pose("Left", S["how3_L"]), hc2),
    ]))

    custom_json = {}
    for term, (cat, desc, steps) in signs.items():
        custom_json[term] = {"category": cat, "description": desc, "keyframes": steps}
        print(f"OK  {term:16s} | {cat:6s} | {len(steps)} solved steps")

    CUSTOM_JSON.write_text(json.dumps(custom_json, indent=2), encoding="utf-8")

    lines = [
        "-- 3D-solved ISL signs directly on Megan skeleton",
        "USE `sambhav_avatar`;",
        "DELETE FROM `sign_dictionary` WHERE `term`='HOW ARE YOU';",
        "",
    ]
    for term, meta in sorted(custom_json.items()):
        kf = sql_escape(json.dumps(meta["keyframes"]))
        desc = sql_escape(meta["description"])
        lines.append(
            f"INSERT INTO `sign_dictionary` (`term`,`category`,`description`,`keyframes_json`,`is_verified`) "
            f"VALUES ('{sql_escape(term)}','{meta['category']}','{desc}','{kf}',1) "
            f"ON DUPLICATE KEY UPDATE `description`=VALUES(`description`), `keyframes_json`=VALUES(`keyframes_json`), `is_verified`=1;"
        )
    CUSTOM_SQL.write_text("\n".join(lines) + "\n", encoding="utf-8")

    seed = json.loads(SEED_JSON.read_text(encoding="utf-8"))
    seed.setdefault("phrases", {})
    for term, meta in custom_json.items():
        if meta["category"] == "PHRASE":
            seed["phrases"][term] = meta["keyframes"]
        else:
            seed["words"][term] = meta["keyframes"]

    FALLBACK_JS.write_text(
        "// Auto-generated from seed_dictionary.json + 3D-solved custom_signs.json\n"
        "window.SAMBHAV_AVATAR_SEED = " + json.dumps(seed) + ";\n",
        encoding="utf-8",
    )

    lex_path = ROOT / "database" / "multilingual_lexicon.json"
    if lex_path.exists():
        lex_obj = json.loads(lex_path.read_text(encoding="utf-8"))
        (ROOT / "assets" / "js" / "lexicon-data.js").write_text(
            "// Auto-generated from database/multilingual_lexicon.json\n"
            "window.SAMBHAV_AVATAR_LEXICON = " + json.dumps(lex_obj, ensure_ascii=False) + ";\n",
            encoding="utf-8",
        )
    print("\nUpdated custom_signs.json, custom_signs.sql, animations-fallback.js, and lexicon-data.js!")


if __name__ == "__main__":
    main()
