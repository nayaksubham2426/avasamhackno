#!/usr/bin/env python3
"""
Clean, Sambhav Avatar-grade authored ISL keyframe poses for all 11 DictAvatar signs.
Replaces noisy 2D MediaPipe output with crisp anatomical poses matching the
actual recorded reference strips (strict 1-hand vs 2-hand discipline!).

Outputs:
  - database/custom_signs.json
  - database/custom_signs.sql
  - assets/js/animations-fallback.js
"""
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEED_JSON = ROOT / "database" / "seed_dictionary.json"
CUSTOM_JSON = ROOT / "database" / "custom_signs.json"
CUSTOM_SQL = ROOT / "database" / "custom_signs.sql"
FALLBACK_JS = ROOT / "assets" / "js" / "animations-fallback.js"

PI = math.pi
DEF = {
    "mixamorigNeck": {"x": round(PI / 12, 4)},
    "mixamorigLeftArm": {"x": 0.0, "y": 0.0, "z": round(-PI / 3, 4)},
    "mixamorigLeftForeArm": {"x": 0.0, "y": round(-PI / 1.5, 4), "z": 0.0},
    "mixamorigLeftHand": {"x": 0.0, "y": 0.0, "z": 0.0},
    "mixamorigRightArm": {"x": 0.0, "y": 0.0, "z": round(PI / 3, 4)},
    "mixamorigRightForeArm": {"x": 0.0, "y": round(PI / 1.5, 4), "z": 0.0},
    "mixamorigRightHand": {"x": 0.0, "y": 0.0, "z": 0.0},
}


def finger_curl(side: str, fingers, amount=1.45):
    sign = -1.0 if side == "Left" else 1.0
    out = {}
    for f in fingers:
        out[f"mixamorig{side}Hand{f}1"] = {"z": round(sign * amount, 4)}
        out[f"mixamorig{side}Hand{f}2"] = {"z": round(sign * amount, 4)}
        out[f"mixamorig{side}Hand{f}3"] = {"z": round(sign * amount * 0.85, 4)}
    return out


def fist(side: str, include_thumb=True):
    d = finger_curl(side, ["Index", "Middle", "Ring", "Pinky"], 1.48)
    if include_thumb:
        sign = -1.0 if side == "Left" else 1.0
        d[f"mixamorig{side}HandThumb1"] = {"y": round(sign * 0.65, 4)}
        d[f"mixamorig{side}HandThumb2"] = {"y": round(-sign * 0.45, 4)}
    return d


def build_steps(pose_dicts):
    """Build Sambhav Avatar incremental [bone, 'rotation', axis, limit, sign] steps returning to DEF."""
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


def make_signs():
    signs = {}

    # 1. NAMASTE (2-hand symmetric: palms pressed flat TOGETHER vertically right at center chest)
    # Measured axes: LeftArm z- pulls inward, LeftForeArm y- bends up/in, LeftHand z- turns palm inward
    namaste_pose = {
        "mixamorigLeftArm": {"x": -0.35, "y": -0.22, "z": -1.16},
        "mixamorigLeftForeArm": {"x": 0.20, "y": -2.30, "z": -0.05},
        "mixamorigLeftHand": {"x": 0.0, "y": 0.0, "z": -0.18},
        "mixamorigRightArm": {"x": -0.35, "y": 0.22, "z": 1.16},
        "mixamorigRightForeArm": {"x": 0.20, "y": 2.30, "z": 0.05},
        "mixamorigRightHand": {"x": 0.0, "y": 0.0, "z": 0.18},
        "mixamorigNeck": {"x": 0.32},
    }
    signs["NAMASTE"] = ("WORD", "Both palms pressed flat together vertically at chest (2-hand).", build_steps([namaste_pose, namaste_pose]))

    # 2. HELLO (1-hand LEFT: flat palm near temple sweeping gently outward — Right arm 100% still)
    hello_1 = {
        "mixamorigLeftArm": {"x": -0.35, "y": -0.05, "z": -0.18},
        "mixamorigLeftForeArm": {"x": -0.35, "y": -1.78, "z": 0.0},
        "mixamorigLeftHand": {"x": 0.0, "y": 0.0, "z": 0.0},
    }
    hello_2 = {
        "mixamorigLeftArm": {"x": -0.22, "y": 0.0, "z": -0.10},
        "mixamorigLeftForeArm": {"x": -0.18, "y": -1.32, "z": 0.0},
        "mixamorigLeftHand": {"x": 0.0, "y": 0.0, "z": 0.0},
    }
    signs["HELLO"] = ("WORD", "Left flat palm near temple moving outward (1-hand).", build_steps([hello_1, hello_2]))

    # 3. BYE (1-hand LEFT: vertical open palm waving side-to-side using LeftForeArm.x — Right arm 100% still)
    bye_1 = {
        "mixamorigLeftArm": {"x": -0.35, "y": -0.05, "z": -0.18},
        "mixamorigLeftForeArm": {"x": -0.22, "y": -1.78, "z": 0.0},
        "mixamorigLeftHand": {"x": 0.0, "y": -0.18, "z": 0.0},
    }
    bye_2 = {
        "mixamorigLeftArm": {"x": -0.35, "y": -0.05, "z": -0.18},
        "mixamorigLeftForeArm": {"x": -0.52, "y": -1.78, "z": 0.0},
        "mixamorigLeftHand": {"x": 0.0, "y": 0.18, "z": 0.0},
    }
    signs["BYE"] = ("WORD", "Left open palm waving left-to-right (1-hand).", build_steps([bye_1, bye_2, bye_1, bye_2]))

    # 4. THANK YOU (1-hand RIGHT: flat palm at chin sweeping down/forward — Left arm 100% still)
    ty_1 = {
        "mixamorigRightArm": {"x": -0.56, "y": 0.14, "z": 0.88},
        "mixamorigRightForeArm": {"x": 0.05, "y": 2.24, "z": 0.0},
        "mixamorigRightHand": {"x": 0.25, "y": 0.55, "z": 0.0},
    }
    ty_2 = {
        "mixamorigRightArm": {"x": -0.45, "y": 0.05, "z": 1.05},
        "mixamorigRightForeArm": {"x": 0.35, "y": 1.55, "z": 0.0},
        "mixamorigRightHand": {"x": 0.18, "y": 0.72, "z": 0.0},
    }
    signs["THANK YOU"] = ("PHRASE", "Right flat palm moves from chin down and forward (1-hand).", build_steps([ty_1, ty_2]))

    # 5. FOOD (1-hand RIGHT: cupped fingers brought to mouth twice — Left arm 100% still)
    food_cup = finger_curl("Right", ["Index", "Middle", "Ring", "Pinky"], 0.65)
    food_cup["mixamorigRightHandThumb1"] = {"y": 0.45}
    food_1 = {
        "mixamorigRightArm": {"x": -0.56, "y": 0.18, "z": 0.86},
        "mixamorigRightForeArm": {"x": 0.02, "y": 2.28, "z": 0.05},
        "mixamorigRightHand": {"x": 0.15, "y": 0.15, "z": 0.12},
        **food_cup,
    }
    food_2 = {
        "mixamorigRightArm": {"x": -0.46, "y": 0.12, "z": 0.94},
        "mixamorigRightForeArm": {"x": 0.10, "y": 2.02, "z": 0.05},
        "mixamorigRightHand": {"x": 0.10, "y": 0.10, "z": 0.08},
        **food_cup,
    }
    signs["FOOD"] = ("WORD", "Right cupped fingers brought toward mouth twice (1-hand).", build_steps([food_1, food_2, food_1]))

    # 6. SORRY (1-hand RIGHT: fist circling over center chest — Left arm 100% still)
    s_fist = fist("Right")
    sorry_1 = {
        "mixamorigRightArm": {"x": -0.32, "y": 0.18, "z": 1.02},
        "mixamorigRightForeArm": {"x": 0.12, "y": 2.15, "z": 0.0},
        "mixamorigRightHand": {"x": 0.0, "y": 0.10, "z": 0.0},
        **s_fist,
    }
    sorry_2 = {
        "mixamorigRightArm": {"x": -0.42, "y": 0.26, "z": 0.90},
        "mixamorigRightForeArm": {"x": 0.02, "y": 2.25, "z": 0.0},
        "mixamorigRightHand": {"x": 0.0, "y": 0.10, "z": 0.0},
        **s_fist,
    }
    sorry_3 = {
        "mixamorigRightArm": {"x": -0.34, "y": 0.10, "z": 0.96},
        "mixamorigRightForeArm": {"x": 0.18, "y": 2.05, "z": 0.0},
        "mixamorigRightHand": {"x": 0.0, "y": 0.10, "z": 0.0},
        **s_fist,
    }
    signs["SORRY"] = ("WORD", "Right fist rubbing in a circle on the chest (1-hand).", build_steps([sorry_1, sorry_2, sorry_3, sorry_1]))

    # 7. WELCOME (1-hand RIGHT: polite open palm sweeping outward in front — matches strip_welcome.png!)
    wel_1 = {
        "mixamorigRightArm": {"x": -0.35, "y": 0.18, "z": 0.85},
        "mixamorigRightForeArm": {"x": 0.18, "y": 1.85, "z": 0.05},
        "mixamorigRightHand": {"x": 0.25, "y": 0.65, "z": 0.0},
    }
    wel_2 = {
        "mixamorigRightArm": {"x": -0.25, "y": -0.15, "z": 0.72},
        "mixamorigRightForeArm": {"x": 0.32, "y": 1.35, "z": 0.0},
        "mixamorigRightHand": {"x": 0.35, "y": 0.70, "z": -0.10},
    }
    signs["WELCOME"] = ("WORD", "Right open palm sweeping smoothly outward (1-hand).", build_steps([wel_1, wel_2]))

    # 8. GOOD MORNING (1-hand RIGHT: thumbs-up GOOD -> open palm rising sun — matches strip_good_morning.png!)
    gm_good_f = finger_curl("Right", ["Index", "Middle", "Ring", "Pinky"], 1.48)
    gm_1 = {
        "mixamorigRightArm": {"x": -0.32, "y": 0.10, "z": 0.82},
        "mixamorigRightForeArm": {"x": 0.05, "y": 1.68, "z": 0.0},
        "mixamorigRightHand": {"x": 0.0, "y": 0.0, "z": 0.0},
        **gm_good_f,
    }
    gm_2 = {
        "mixamorigRightArm": {"x": -0.22, "y": 0.05, "z": 0.88},
        "mixamorigRightForeArm": {"x": 0.30, "y": 1.82, "z": 0.0},
        "mixamorigRightHand": {"x": 0.35, "y": 0.75, "z": 0.0},
    }
    gm_3 = {
        "mixamorigRightArm": {"x": -0.52, "y": 0.05, "z": 0.55},
        "mixamorigRightForeArm": {"x": 0.0, "y": 1.52, "z": 0.0},
        "mixamorigRightHand": {"x": 0.20, "y": 0.65, "z": 0.0},
    }
    signs["GOOD MORNING"] = ("PHRASE", "Right thumbs-up GOOD followed by open hand rising (1-hand).", build_steps([gm_1, gm_2, gm_3]))

    # 9. GOOD AFTERNOON (1-hand RIGHT: thumbs-up GOOD -> open hand overhead — matches strip_good_afternoon.png!)
    ga_1 = {
        "mixamorigRightArm": {"x": -0.32, "y": 0.10, "z": 0.82},
        "mixamorigRightForeArm": {"x": 0.05, "y": 1.68, "z": 0.0},
        "mixamorigRightHand": {"x": 0.0, "y": 0.0, "z": 0.0},
        **gm_good_f,
    }
    ga_2 = {
        "mixamorigRightArm": {"x": -0.45, "y": 0.0, "z": 0.08},
        "mixamorigRightForeArm": {"x": -0.35, "y": 1.58, "z": 0.0},
        "mixamorigRightHand": {"x": -0.25, "y": 0.45, "z": 0.0},
    }
    ga_3 = {
        "mixamorigRightArm": {"x": -0.35, "y": 0.0, "z": 0.14},
        "mixamorigRightForeArm": {"x": -0.20, "y": 1.40, "z": 0.0},
        "mixamorigRightHand": {"x": -0.10, "y": 0.45, "z": 0.0},
    }
    signs["GOOD AFTERNOON"] = ("PHRASE", "Right thumbs-up GOOD followed by sun overhead opening (1-hand).", build_steps([ga_1, ga_2, ga_3]))

    # 10. I (2-hand: left index up, right index pointing at it — matches strip_i.png ISL!)
    l_idx = finger_curl("Left", ["Middle", "Ring", "Pinky"], 1.48)
    l_idx["mixamorigLeftHandThumb1"] = {"y": -0.6}
    r_idx = finger_curl("Right", ["Middle", "Ring", "Pinky"], 1.48)
    r_idx["mixamorigRightHandThumb1"] = {"y": 0.6}
    i_pose = {
        "mixamorigLeftArm": {"x": -0.45, "y": -0.12, "z": 0.72 * -1.0},
        "mixamorigLeftForeArm": {"x": -0.15, "y": -1.82, "z": 0.0},
        "mixamorigLeftHand": {"x": 0.0, "y": 0.25, "z": 0.0},
        "mixamorigRightArm": {"x": -0.48, "y": 0.18, "z": 0.72},
        "mixamorigRightForeArm": {"x": -0.10, "y": 1.85, "z": 0.0},
        "mixamorigRightHand": {"x": 0.0, "y": -0.20, "z": 0.0},
        **l_idx,
        **r_idx,
    }
    signs["I"] = ("WORD", "Index fingers meet in front of chest (2-hand ISL 'I').", build_steps([i_pose, i_pose]))

    # 11. WANT (2-hand: both open palms upward pulling gently inward — matches strip_want.png!)
    want_1 = {
        "mixamorigLeftArm": {"x": -0.35, "y": 0.0, "z": 0.72 * -1.0},
        "mixamorigLeftForeArm": {"x": 0.28, "y": -1.35, "z": 0.0},
        "mixamorigLeftHand": {"x": 0.35, "y": -0.65, "z": 0.0},
        "mixamorigRightArm": {"x": -0.35, "y": 0.0, "z": 0.72},
        "mixamorigRightForeArm": {"x": 0.28, "y": 1.35, "z": 0.0},
        "mixamorigRightHand": {"x": 0.35, "y": 0.65, "z": 0.0},
    }
    want_curl_l = finger_curl("Left", ["Index", "Middle", "Ring", "Pinky"], 0.45)
    want_curl_r = finger_curl("Right", ["Index", "Middle", "Ring", "Pinky"], 0.45)
    want_2 = {
        "mixamorigLeftArm": {"x": -0.25, "y": 0.0, "z": -0.82},
        "mixamorigLeftForeArm": {"x": 0.18, "y": -1.78, "z": 0.0},
        "mixamorigLeftHand": {"x": 0.35, "y": -0.65, "z": 0.0},
        "mixamorigRightArm": {"x": -0.25, "y": 0.0, "z": 0.82},
        "mixamorigRightForeArm": {"x": 0.18, "y": 1.78, "z": 0.0},
        "mixamorigRightHand": {"x": 0.35, "y": 0.65, "z": 0.0},
        **want_curl_l,
        **want_curl_r,
    }
    signs["WANT"] = ("WORD", "Both palms open upward pulling gently toward body (2-hand).", build_steps([want_1, want_2]))

    return signs


def sql_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")


def main():
    authored = make_signs()
    custom_json = {}
    for term, (cat, desc, steps) in authored.items():
        custom_json[term] = {
            "category": cat,
            "description": desc,
            "keyframes": steps,
        }
        print(f"OK  {term:16s} | {cat:6s} | {len(steps)} clean steps")

    CUSTOM_JSON.write_text(json.dumps(custom_json, indent=2), encoding="utf-8")

    # Safe MySQL SQL
    lines = [
        "-- Clean authored ISL signs (matching DictAvatar reference strips)",
        "USE `sambhav_avatar`;",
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

    # Merge into animations-fallback.js preserving original A-Z + 4 words
    seed = json.loads(SEED_JSON.read_text(encoding="utf-8"))
    seed.setdefault("phrases", {})
    for term, meta in custom_json.items():
        if meta["category"] == "PHRASE":
            seed["phrases"][term] = meta["keyframes"]
        else:
            seed["words"][term] = meta["keyframes"]

    FALLBACK_JS.write_text(
        "// Auto-generated from seed_dictionary.json + authored custom_signs.json\n"
        "window.SAMBHAV_AVATAR_SEED = " + json.dumps(seed) + ";\n",
        encoding="utf-8",
    )
    print(f"\nSaved {len(custom_json)} clean authored signs to JSON, SQL, and animations-fallback.js.")


if __name__ == "__main__":
    main()
