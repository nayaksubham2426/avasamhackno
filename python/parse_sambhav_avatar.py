#!/usr/bin/env python3
"""
Extracts Sambhav Avatar JS animations (defaultPose, A-Z alphabets, and Words)
into clean JSON keyframes, generates:
  1. assets/js/animations-fallback.js  (for offline/fallback viewer)
  2. database/sambhav_avatar.sql             (complete XAMPP MySQL schema + seed data)
  3. database/seed_dictionary.json     (clean portable JSON for Python/PHP integration)

Also verifies every bone name against every GLB avatar in assets/models/.
"""
import json
import math
import pathlib
import re
import struct

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC_ANIM = ROOT.parent / "sign-kit-source" / "client" / "src" / "Animations"

PUSH_RE = re.compile(
    r'animations\.push\(\s*\[\s*["\']([^"\']+)["\']\s*,\s*["\']([^"\']+)["\']\s*,\s*["\']([^"\']+)["\']\s*,\s*([^,\]]+?)\s*,\s*["\']([+-])["\']\s*\]\s*\)'
)
REF_PUSH_RE = re.compile(r'ref\.animations\.push\(\s*animations\s*\)')


def safe_eval_angle(expr: str) -> float:
    cleaned = expr.strip().replace("Math.PI", "pi")
    if not re.fullmatch(r'[\d\s+\-*/().pi]+', cleaned):
        raise ValueError(f"Unexpected expression in animation: {expr!r}")
    return round(float(eval(cleaned, {"__builtins__": {}}, {"pi": math.pi})), 6)


def parse_animation_js(path: pathlib.Path):
    text = path.read_text(encoding="utf-8")
    steps = []
    current = []
    for line in text.splitlines():
        m = PUSH_RE.search(line)
        if m:
            bone, action, axis, val_expr, sign = m.groups()
            current.append([bone, action, axis, safe_eval_angle(val_expr), sign])
        elif REF_PUSH_RE.search(line):
            steps.append(current)
            current = []
    if current:
        steps.append(current)
    return steps


def check_bones_in_glb(glb_path: pathlib.Path):
    data = glb_path.read_bytes()
    chunk_len, _ = struct.unpack_from("<II", data, 12)
    j = json.loads(data[20:20 + chunk_len].decode("utf-8"))
    nodes = [n.get("name", "") for n in j.get("nodes", [])]
    return set(n.replace(":", "") for n in nodes)


def sql_escape(s: str) -> str:
    return (
        s.replace("\\", "\\\\")
         .replace("'", "\\'")
         .replace("\r", "")
         .replace("\n", "\\n")
    )


def main():
    if not SRC_ANIM.exists():
        raise SystemExit(f"Source animations not found at: {SRC_ANIM}")

    default_pose = parse_animation_js(SRC_ANIM / "defaultPose.js")
    alphabets = {}
    for p in sorted((SRC_ANIM / "Alphabets").glob("*.js")):
        alphabets[p.stem.upper()] = parse_animation_js(p)

    words = {}
    for p in sorted((SRC_ANIM / "Words").glob("*.js")):
        words[p.stem.upper()] = parse_animation_js(p)

    all_bones = set()
    for group in [default_pose] + list(alphabets.values()) + list(words.values()):
        for step in group:
            for item in step:
                all_bones.add(item[0])

    print(f"Parsed defaultPose ({len(default_pose)} steps), "
          f"{len(alphabets)} alphabets, {len(words)} words ({', '.join(words.keys())}).")
    print(f"Total unique Mixamo bones used: {len(all_bones)}")

    # Verify bone coverage across every avatar GLB
    glbs = sorted((ROOT / "assets" / "models" / "avatars").glob("*.glb")) + [
        ROOT / "assets" / "models" / "xbot" / "xbot.glb",
        ROOT / "assets" / "models" / "ybot" / "ybot.glb",
    ]
    print("\nAvatar bone compatibility report:")
    for g in glbs:
        if g.exists():
            bones = check_bones_in_glb(g)
            missing = sorted(all_bones - bones)
            print(f"  {g.name:15s}: {'OK (100%)' if not missing else f'MISSING {len(missing)}: {missing[:5]}'}")

    # Save portable JSON
    payload = {
        "defaultPose": default_pose,
        "alphabets": alphabets,
        "words": words,
    }
    (ROOT / "database" / "seed_dictionary.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )

    # Save JS fallback
    js_out = (
        "// Auto-generated from Sambhav Avatar repository via python/parse_sambhav_avatar.py\n"
        "// Used as instant client-side fallback when MySQL API is unavailable.\n"
        "window.SAMBHAV_AVATAR_SEED = " + json.dumps(payload) + ";\n"
    )
    (ROOT / "assets" / "js" / "animations-fallback.js").write_text(js_out, encoding="utf-8")

    # Build SQL file
    sql_lines = [
        "-- Sambhav Avatar ISL Toolkit (PHP + MySQL / XAMPP Edition)",
        "-- Import this file in phpMyAdmin (http://localhost/phpmyadmin)",
        "",
        "CREATE DATABASE IF NOT EXISTS `sambhav_avatar` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;",
        "USE `sambhav_avatar`;",
        "",
        "DROP TABLE IF EXISTS `feedback`;",
        "DROP TABLE IF EXISTS `videos`;",
        "DROP TABLE IF EXISTS `sign_dictionary`;",
        "DROP TABLE IF EXISTS `avatars`;",
        "",
        "CREATE TABLE `avatars` (",
        "  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,",
        "  `slug` VARCHAR(64) NOT NULL UNIQUE,",
        "  `display_name` VARCHAR(100) NOT NULL,",
        "  `gender_style` VARCHAR(50) NOT NULL DEFAULT 'Human',",
        "  `model_path` VARCHAR(255) NOT NULL,",
        "  `preview_image` VARCHAR(255) NOT NULL DEFAULT '',",
        "  `description` VARCHAR(255) NOT NULL DEFAULT '',",
        "  `camera_y` FLOAT NOT NULL DEFAULT 1.4,",
        "  `camera_z` FLOAT NOT NULL DEFAULT 1.6,",
        "  `is_active` TINYINT(1) NOT NULL DEFAULT 0,",
        "  `is_human` TINYINT(1) NOT NULL DEFAULT 1,",
        "  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,",
        "  PRIMARY KEY (`id`)",
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",
        "",
        "CREATE TABLE `sign_dictionary` (",
        "  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,",
        "  `term` VARCHAR(120) NOT NULL,",
        "  `category` ENUM('ALPHABET','WORD','PHRASE') NOT NULL DEFAULT 'WORD',",
        "  `description` VARCHAR(255) NOT NULL DEFAULT '',",
        "  `keyframes_json` LONGTEXT NOT NULL,",
        "  `is_verified` TINYINT(1) NOT NULL DEFAULT 0,",
        "  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,",
        "  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,",
        "  PRIMARY KEY (`id`),",
        "  UNIQUE KEY `uniq_term_cat` (`term`, `category`)",
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",
        "",
        "CREATE TABLE `videos` (",
        "  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,",
        "  `video_code` VARCHAR(32) NOT NULL UNIQUE,",
        "  `title` VARCHAR(180) NOT NULL,",
        "  `description` TEXT NOT NULL,",
        "  `created_by` VARCHAR(120) NOT NULL,",
        "  `visibility` ENUM('PUBLIC','PRIVATE') NOT NULL DEFAULT 'PUBLIC',",
        "  `content` LONGTEXT NOT NULL,",
        "  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,",
        "  PRIMARY KEY (`id`)",
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",
        "",
        "CREATE TABLE `feedback` (",
        "  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,",
        "  `name` VARCHAR(120) NOT NULL,",
        "  `email` VARCHAR(160) NOT NULL DEFAULT '',",
        "  `rating` TINYINT UNSIGNED NOT NULL DEFAULT 5,",
        "  `message` TEXT NOT NULL,",
        "  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,",
        "  PRIMARY KEY (`id`)",
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",
        "",
        "-- Seed Avatar (Megan only)",
        "INSERT INTO `avatars` (`slug`,`display_name`,`gender_style`,`model_path`,`preview_image`,`description`,`camera_y`,`camera_z`,`is_active`,`is_human`) VALUES",
        "('megan','Megan','Human Female','assets/models/avatars/Megan.glb','assets/img/avatar_megan.png','Mixamo-rigged human female avatar (all finger bones verified).',1.35,1.55,1,1);",
        "",
        "-- Seed Sign Dictionary (Default pose + 26 ISL Alphabets + 4 original Sambhav Avatar words)",
    ]

    def insert_sign(term, cat, desc, frames, verified=1):
        kf = sql_escape(json.dumps(frames))
        d = sql_escape(desc)
        t = sql_escape(term)
        sql_lines.append(
            f"INSERT INTO `sign_dictionary` (`term`,`category`,`description`,`keyframes_json`,`is_verified`) "
            f"VALUES ('{t}','{cat}','{d}','{kf}',{verified});"
        )

    insert_sign("DEFAULT_POSE", "WORD", "Neutral resting ISL signing pose", default_pose, 1)
    for letter, frames in sorted(alphabets.items()):
        insert_sign(letter, "ALPHABET", f"ISL alphabet letter {letter} (extracted from Sambhav Avatar)", frames, 1)

    word_descs = {
        "HOME": "Original Sambhav Avatar ISL sign for HOME",
        "PERSON": "Original Sambhav Avatar ISL sign for PERSON",
        "TIME": "Original Sambhav Avatar ISL sign for TIME",
        "YOU": "Original Sambhav Avatar ISL sign for YOU",
    }
    for word, frames in sorted(words.items()):
        insert_sign(word, "WORD", word_descs.get(word, f"ISL sign for {word}"), frames, 1)

    sql_lines += [
        "",
        "-- Sample demo video",
        "INSERT INTO `videos` (`video_code`,`title`,`description`,`created_by`,`visibility`,`content`) VALUES",
        "('DEMO-ISL-001','Welcome Demo: You Time Home Person','Sample video testing all 4 original Sambhav Avatar word signs plus fingerspelling.','Sambhav Avatar Admin','PUBLIC','YOU TIME HOME PERSON HELLO');",
        "",
    ]

    (ROOT / "database" / "sambhav_avatar.sql").write_text("\n".join(sql_lines), encoding="utf-8")
    print(f"\nGenerated database/sambhav_avatar.sql ({len(sql_lines)} lines)")
    print("Generated assets/js/animations-fallback.js")
    print("Generated database/seed_dictionary.json")


if __name__ == "__main__":
    main()
