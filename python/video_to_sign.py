#!/usr/bin/env python3
"""
Exact 3D Quaternion Video-to-Megan ISL Keyframe Converter
(MediaPipe 1.5 Tasks API + OpenCV + NumPy)
------------------------------------------------------------------
Runs 100% locally on CPU (0 AI tokens).
Uses exact shortest-arc quaternion alignment for Left/Right upper arms,
forearms, palm orientation (hands), and all 21 finger joints per hand.

NOTE: Uses unmirrored front-camera video mapping (confirmed on DictAvatar
clips where shirt text reads left-to-right):
  - MediaPipe pose 11/13/15 -> signer's real LEFT arm (Megan's +X side)
  - MediaPipe pose 12/14/16 -> signer's real RIGHT arm (Megan's -X side)
  - MediaPipe coord (x right, y down, z away) -> Megan frame (+x, -y, -z)
"""
import json
import math
import pathlib
import sys
import numpy as np
import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "python" / "models"
POSE_MODEL = MODELS_DIR / "pose_landmarker_lite.task"
HAND_MODEL = MODELS_DIR / "hand_landmarker.task"
SEED_JSON = ROOT / "database" / "seed_dictionary.json"
CUSTOM_JSON = ROOT / "database" / "custom_signs.json"
CUSTOM_SQL = ROOT / "database" / "custom_signs.sql"
FALLBACK_JS = ROOT / "assets" / "js" / "animations-fallback.js"

VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".avi"}

BONE_REST_DIR = {
    "Left": np.array([1.0, 0.0, 0.0], dtype=np.float64),
    "Right": np.array([-1.0, 0.0, 0.0], dtype=np.float64),
}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def normalize(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n > 1e-6 else np.array([0.0, 1.0, 0.0])


def mp_to_avatar_vec(a, b) -> np.ndarray:
    return normalize(np.array([b.x - a.x, -(b.y - a.y), -(b.z - a.z)], dtype=np.float64))


def quat_mul(q1, q2):
    x1, y1, z1, w1 = q1
    x2, y2, z2, w2 = q2
    return np.array([
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
    ], dtype=np.float64)


def quat_conj(q):
    return np.array([-q[0], -q[1], -q[2], q[3]], dtype=np.float64)


def quat_rotate_vec(q, v):
    vq = np.array([v[0], v[1], v[2], 0.0], dtype=np.float64)
    return quat_mul(quat_mul(q, vq), quat_conj(q))[:3]


def quat_from_two_vectors(u, v):
    u = normalize(u)
    v = normalize(v)
    dot = clamp(float(np.dot(u, v)), -1.0, 1.0)
    if dot > 0.99999:
        return np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64)
    if dot < -0.99999:
        axis = np.cross(np.array([0.0, 0.0, 1.0]), u)
        if np.linalg.norm(axis) < 1e-4:
            axis = np.cross(np.array([0.0, 1.0, 0.0]), u)
        axis = normalize(axis)
        return np.array([axis[0], axis[1], axis[2], 0.0], dtype=np.float64)
    c = np.cross(u, v)
    q = np.array([c[0], c[1], c[2], 1.0 + dot], dtype=np.float64)
    return q / np.linalg.norm(q)


def quat_from_basis(x_axis, y_axis, z_axis):
    m = np.column_stack([normalize(x_axis), normalize(y_axis), normalize(z_axis)])
    tr = np.trace(m)
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2.0
        w = 0.25 * s
        x = (m[2, 1] - m[1, 2]) / s
        y = (m[0, 2] - m[2, 0]) / s
        z = (m[1, 0] - m[0, 1]) / s
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2.0
        w = (m[2, 1] - m[1, 2]) / s
        x = 0.25 * s
        y = (m[0, 1] + m[1, 0]) / s
        z = (m[0, 2] + m[2, 0]) / s
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2.0
        w = (m[0, 2] - m[2, 0]) / s
        x = (m[0, 1] + m[1, 0]) / s
        y = 0.25 * s
        z = (m[1, 2] + m[2, 1]) / s
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2.0
        w = (m[1, 0] - m[0, 1]) / s
        x = (m[0, 2] + m[2, 0]) / s
        y = (m[1, 2] + m[2, 1]) / s
        z = 0.25 * s
    q = np.array([x, y, z, w], dtype=np.float64)
    return q / np.linalg.norm(q)


def quat_to_euler_xyz(q):
    """Exact Three.js Euler(..., 'XYZ') decomposition."""
    x, y, z, w = q
    m00 = 1 - 2 * (y * y + z * z)
    m01 = 2 * (x * y - z * w)
    m02 = 2 * (x * z + y * w)
    m11 = 1 - 2 * (x * x + z * z)
    m12 = 2 * (y * z - x * w)
    m21 = 2 * (y * z + x * w)
    m22 = 1 - 2 * (x * x + y * y)

    ey = math.asin(clamp(m02, -1.0, 1.0))
    if abs(m02) < 0.9999999:
        ex = math.atan2(-m12, m22)
        ez = math.atan2(-m01, m00)
    else:
        ex = math.atan2(m21, m11)
        ez = 0.0
    return (round(ex, 3), round(ey, 3), round(ez, 3))


def solve_arm_chain(shoulder, elbow, wrist, side: str, world_plm=None):
    """
    Exact 3D arm + forearm orientation using shortest-arc quaternions.
    Clamps Z depth safely so arms never swing behind Megan's back when
    a hand is occluded or resting outside the webcam frame.
    """
    u_2d = mp_to_avatar_vec(shoulder, elbow)
    f_2d = mp_to_avatar_vec(elbow, wrist)

    if world_plm is not None:
        if side == "Left":
            s, e, w = world_plm[11], world_plm[13], world_plm[15]
        else:
            s, e, w = world_plm[12], world_plm[14], world_plm[16]
        u_w = mp_to_avatar_vec(s, e)
        f_w = mp_to_avatar_vec(e, w)
        u_world = normalize(0.45 * u_2d + 0.55 * u_w)
        f_world = normalize(0.45 * f_2d + 0.55 * f_w)
    else:
        u_world, f_world = u_2d, f_2d

    # Prevent occluded or out-of-frame arms from clipping behind Megan's back
    if u_world[2] < -0.05:
        u_world = normalize(np.array([u_world[0], u_world[1], -0.05]))
    if f_world[2] < 0.18 and abs(f_world[0]) < 0.92:
        f_world = normalize(np.array([f_world[0], f_world[1], max(f_world[2], 0.38)]))

    # If a hand is resting off the bottom of the frame, keep it gently lowered in front
    if wrist.y > 0.98 or getattr(wrist, "visibility", 1.0) < 0.35:
        rest_side = 0.55 if side == "Left" else -0.55
        u_world = normalize(np.array([rest_side, -0.82, 0.12]))
        f_world = normalize(np.array([rest_side * 0.2, -0.65, 0.65]))

    rest_dir = BONE_REST_DIR[side]

    q_arm = quat_from_two_vectors(rest_dir, u_world)
    f_local = quat_rotate_vec(quat_conj(q_arm), f_world)
    q_fore = quat_from_two_vectors(rest_dir, f_local)

    ax, ay, az = quat_to_euler_xyz(q_arm)
    fx, fy, fz = quat_to_euler_xyz(q_fore)

    q_fore_world = quat_mul(q_arm, q_fore)
    return {
        f"mixamorig{side}Arm": {"x": ax, "y": ay, "z": az},
        f"mixamorig{side}ForeArm": {"x": fx, "y": fy, "z": fz},
    }, q_fore_world


def solve_hand_orientation(h_wlm, side: str, q_fore_world):
    """Align Megan's wrist/palm using 3D hand world landmarks + finger curls."""
    w = np.array([h_wlm[0].x, -h_wlm[0].y, -h_wlm[0].z], dtype=np.float64)
    idx_m = np.array([h_wlm[5].x, -h_wlm[5].y, -h_wlm[5].z], dtype=np.float64)
    mid_m = np.array([h_wlm[9].x, -h_wlm[9].y, -h_wlm[9].z], dtype=np.float64)
    pnk_m = np.array([h_wlm[17].x, -h_wlm[17].y, -h_wlm[17].z], dtype=np.float64)

    fwd = normalize(mid_m - w)
    # Transform palm pointing direction into forearm local space
    fwd_local = quat_rotate_vec(quat_conj(q_fore_world), fwd)
    q_hand_local = quat_from_two_vectors(BONE_REST_DIR[side], fwd_local)

    # Also align palm normal (twist around finger axis) for flat palms (namaste/hello/thank you)
    if side == "Left":
        palm_up = normalize(np.cross(pnk_m - w, idx_m - w))
        rest_up = np.array([0.0, 0.0, -1.0], dtype=np.float64)
    else:
        palm_up = normalize(np.cross(idx_m - w, pnk_m - w))
        rest_up = np.array([0.0, 0.0, -1.0], dtype=np.float64)

    # Combine direction + roll cleanly via orthonormal hand basis
    palm_up_local = quat_rotate_vec(quat_conj(q_fore_world), palm_up)
    if side == "Left":
        bx = normalize(fwd_local)
        bz = normalize(np.cross(bx, palm_up_local))
        by = normalize(np.cross(bz, bx))
        q_target = quat_from_basis(bx, by, bz)
    else:
        bx = normalize(-fwd_local)
        bz = normalize(np.cross(palm_up_local, -bx))
        by = normalize(np.cross(bz, bx))
        q_target = quat_from_basis(bx, by, bz)

    # Blend safely with pure pointing quaternion to avoid extreme wrist twist
    dot = float(np.dot(q_hand_local, q_target))
    if dot < 0:
        q_target = -q_target
    q_blend = 0.65 * q_hand_local + 0.35 * q_target
    q_blend /= np.linalg.norm(q_blend)
    hx, hy, hz = quat_to_euler_xyz(q_blend)

    # Clamp wrist to human anatomical limits
    out = {
        f"mixamorig{side}Hand": {
            "x": round(clamp(hx, -1.35, 1.35), 3),
            "y": round(clamp(hy, -1.1, 1.1), 3),
            "z": round(clamp(hz, -1.1, 1.1), 3),
        }
    }

    # Finger curls
    sign = -1.0 if side == "Left" else 1.0
    prefix = f"mixamorig{side}Hand"
    for fname, mcp, pip, dip, tip in [
        ("Index", 5, 6, 7, 8),
        ("Middle", 9, 10, 11, 12),
        ("Ring", 13, 14, 15, 16),
        ("Pinky", 17, 18, 19, 20),
    ]:
        p0 = np.array([h_wlm[mcp].x, -h_wlm[mcp].y, -h_wlm[mcp].z])
        p1 = np.array([h_wlm[pip].x, -h_wlm[pip].y, -h_wlm[pip].z])
        p3 = np.array([h_wlm[tip].x, -h_wlm[tip].y, -h_wlm[tip].z])
        v1, v2 = p1 - p0, p3 - p1
        n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
        if n1 > 1e-6 and n2 > 1e-6:
            curl = math.acos(clamp(float(np.dot(v1, v2) / (n1 * n2)), -1.0, 1.0)) * 1.15
            if curl > 0.42:
                val = round(sign * clamp(curl, 0.0, 1.48), 3)
                out[f"{prefix}{fname}1"] = {"z": val}
                out[f"{prefix}{fname}2"] = {"z": val}
                out[f"{prefix}{fname}3"] = {"z": round(val * 0.85, 3)}
    # Thumb curl
    t0 = np.array([h_wlm[1].x, -h_wlm[1].y, -h_wlm[1].z])
    t1 = np.array([h_wlm[2].x, -h_wlm[2].y, -h_wlm[2].z])
    t3 = np.array([h_wlm[4].x, -h_wlm[4].y, -h_wlm[4].z])
    tv1, tv2 = t1 - t0, t3 - t1
    tn1, tn2 = np.linalg.norm(tv1), np.linalg.norm(tv2)
    if tn1 > 1e-6 and tn2 > 1e-6:
        tcurl = math.acos(clamp(float(np.dot(tv1, tv2) / (tn1 * tn2)), -1.0, 1.0))
        if tcurl > 0.35:
            out[f"{prefix}Thumb1"] = {"y": round(sign * clamp(tcurl * 0.75, 0.0, 0.9), 3)}
    return out


def default_state() -> dict:
    return {
        "mixamorigNeck": {"x": 0.262},
        "mixamorigLeftArm": {"x": 0.0, "y": 0.0, "z": -1.047},
        "mixamorigLeftForeArm": {"x": 0.0, "y": -2.094, "z": 0.0},
        "mixamorigLeftHand": {"x": 0.0, "y": 0.0, "z": 0.0},
        "mixamorigRightArm": {"x": 0.0, "y": 0.0, "z": 1.047},
        "mixamorigRightForeArm": {"x": 0.0, "y": 2.094, "z": 0.0},
        "mixamorigRightHand": {"x": 0.0, "y": 0.0, "z": 0.0},
    }


def smooth_states(states: list, window: int = 3) -> list:
    if len(states) < window:
        return states
    half = window // 2
    out = []
    for i in range(len(states)):
        lo, hi = max(0, i - half), min(len(states), i + half + 1)
        merged = {}
        all_bones = set().union(*(s.keys() for s in states[lo:hi]))
        for b in all_bones:
            all_axes = set().union(*(s.get(b, {}).keys() for s in states[lo:hi]))
            merged[b] = {}
            for ax in all_axes:
                vals = [s.get(b, {}).get(ax, 0.0) for s in states[lo:hi]]
                merged[b][ax] = round(float(sum(vals) / len(vals)), 3)
        out.append(merged)
    return out


def frame_dict_to_step(prev_state: dict, target_state: dict) -> list:
    step = []
    all_bones = set(prev_state.keys()) | set(target_state.keys())
    for bone in sorted(all_bones):
        p_axes = prev_state.get(bone, {})
        t_axes = target_state.get(bone, {})
        for axis in sorted(set(p_axes.keys()) | set(t_axes.keys())):
            prev_v = float(p_axes.get(axis, 0.0))
            targ_v = float(t_axes.get(axis, 0.0))
            if abs(targ_v - prev_v) < 0.06:
                continue
            step.append([bone, "rotation", axis, round(targ_v, 3), "+" if targ_v >= prev_v else "-"])
    return step


def extract_video(video_path: pathlib.Path, pose_det, hand_det, max_poses: int = 6):
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    stride = max(1, int(round(fps / 8.0)))  # ~8 samples/sec
    samples = []
    frame_idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx % stride == 0:
            # Downscale large 1080p frames for fast accurate MediaPipe detection
            h, w = frame.shape[:2]
            if w > 960:
                frame = cv2.resize(frame, (960, int(h * 960 / w)))
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

            state = default_state()
            q_fore_map = {
                "Left": np.array([0.0, 0.0, 0.0, 1.0]),
                "Right": np.array([0.0, 0.0, 0.0, 1.0]),
            }

            pose_res = pose_det.detect(mp_img)
            if pose_res.pose_landmarks:
                plm = pose_res.pose_landmarks[0]
                wplm = pose_res.pose_world_landmarks[0] if pose_res.pose_world_landmarks else None
                if len(plm) > 16:
                    l_dict, q_lf = solve_arm_chain(plm[11], plm[13], plm[15], "Left", wplm)
                    r_dict, q_rf = solve_arm_chain(plm[12], plm[14], plm[16], "Right", wplm)
                    state.update(l_dict)
                    state.update(r_dict)
                    q_fore_map["Left"] = q_lf
                    q_fore_map["Right"] = q_rf

                    # If wrists are very close together (e.g. NAMASTE), keep arms symmetric in front
                    l_w_pt = np.array([plm[15].x, plm[15].y])
                    r_w_pt = np.array([plm[16].x, plm[16].y])
                    if float(np.linalg.norm(l_w_pt - r_w_pt)) < 0.14:
                        state["mixamorigLeftArm"] = dict(state["mixamorigRightArm"], y=-state["mixamorigRightArm"]["y"], z=-state["mixamorigRightArm"]["z"])
                        state["mixamorigLeftForeArm"] = dict(state["mixamorigRightForeArm"], y=-state["mixamorigRightForeArm"]["y"], z=-state["mixamorigRightForeArm"]["z"])

                    # Match each detected hand to whichever wrist is closer in 2D image space!
                    hand_res = hand_det.detect(mp_img)
                    if hand_res.hand_landmarks:
                        l_wrist = l_w_pt
                        r_wrist = r_w_pt
                        hw_list = hand_res.hand_world_landmarks or hand_res.hand_landmarks
                        for h_lm, h_wlm in zip(hand_res.hand_landmarks, hw_list):
                            hw_pt = np.array([h_lm[0].x, h_lm[0].y])
                            d_l = float(np.linalg.norm(hw_pt - l_wrist))
                            d_r = float(np.linalg.norm(hw_pt - r_wrist))
                            side = "Left" if d_l <= d_r else "Right"
                            state.update(solve_hand_orientation(h_wlm, side, q_fore_map[side]))

                    if float(np.linalg.norm(l_w_pt - r_w_pt)) < 0.14:
                        rh = state.get("mixamorigRightHand", {})
                        state["mixamorigLeftHand"] = {
                            "x": rh.get("x", 0.0),
                            "y": -rh.get("y", 0.0),
                            "z": -rh.get("z", 0.0),
                        }

            samples.append(state)
        frame_idx += 1

    cap.release()
    if not samples:
        raise RuntimeError(f"No readable frames in {video_path}")

    samples = smooth_states(samples, window=3)

    if len(samples) > max_poses:
        idxs = np.linspace(0, len(samples) - 1, max_poses, dtype=int)
        chosen = [samples[i] for i in idxs]
    else:
        chosen = samples

    steps = []
    prev = default_state()
    for st in chosen:
        s = frame_dict_to_step(prev, st)
        if s:
            steps.append(s)
            prev = st

    back = frame_dict_to_step(prev, default_state())
    if back:
        steps.append(back)

    return steps, len(samples)


def sql_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")


def update_outputs(custom_signs: dict):
    CUSTOM_JSON.write_text(json.dumps(custom_signs, indent=2), encoding="utf-8")

    lines = [
        "-- Auto-generated custom ISL signs from DictAvatar / raw_videos via python/video_to_sign.py",
        "USE `sambhav_avatar`;",
        "",
    ]
    for term, meta in sorted(custom_signs.items()):
        cat = meta["category"]
        kf = sql_escape(json.dumps(meta["keyframes"]))
        desc = sql_escape(meta.get("description", f"Extracted from {term}"))
        lines.append(
            f"INSERT INTO `sign_dictionary` (`term`,`category`,`description`,`keyframes_json`,`is_verified`) "
            f"VALUES ('{sql_escape(term)}','{cat}','{desc}','{kf}',0) "
            f"ON DUPLICATE KEY UPDATE `description`=VALUES(`description`), `keyframes_json`=VALUES(`keyframes_json`);"
        )
    CUSTOM_SQL.write_text("\n".join(lines) + "\n", encoding="utf-8")

    seed = json.loads(SEED_JSON.read_text(encoding="utf-8"))
    seed.setdefault("phrases", {})
    for term, meta in custom_signs.items():
        if meta["category"] == "PHRASE":
            seed["phrases"][term] = meta["keyframes"]
        elif meta["category"] == "ALPHABET":
            seed["alphabets"][term] = meta["keyframes"]
        else:
            seed["words"][term] = meta["keyframes"]

    FALLBACK_JS.write_text(
        "// Auto-generated from seed_dictionary.json + custom_signs.json\n"
        "window.SAMBHAV_AVATAR_SEED = " + json.dumps(seed) + ";\n",
        encoding="utf-8",
    )


def main():
    if not POSE_MODEL.exists() or not HAND_MODEL.exists():
        raise SystemExit(f"MediaPipe models missing in {MODELS_DIR}")

    in_dir = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "raw_videos"
    if not in_dir.exists():
        raise SystemExit(f"Folder not found: {in_dir}")

    videos = sorted([p for p in in_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS])
    if not videos:
        print(f"Ready! Drop .mp4/.mov/.webm files into: {in_dir}")
        return

    pose_opts = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(POSE_MODEL)),
        num_poses=1,
    )
    hand_opts = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(HAND_MODEL)),
        num_hands=2,
    )

    custom_signs = {}
    with vision.PoseLandmarker.create_from_options(pose_opts) as pose_det, \
         vision.HandLandmarker.create_from_options(hand_opts) as hand_det:
        for vp in videos:
            term = vp.stem.replace("_", " ").replace("-", " ").strip().upper()
            category = "PHRASE" if " " in term else "WORD"
            steps, n_samples = extract_video(vp, pose_det, hand_det)
            custom_signs[term] = {
                "category": category,
                "description": f"Extracted from {vp.name} ({n_samples} sampled frames)",
                "keyframes": steps,
            }
            print(f"OK  {vp.name:24s} -> {category:6s} '{term}' ({len(steps)} keyframe steps)")

    update_outputs(custom_signs)
    print(f"\nUpdated:\n  - {CUSTOM_JSON}\n  - {CUSTOM_SQL}\n  - {FALLBACK_JS}")


if __name__ == "__main__":
    main()
