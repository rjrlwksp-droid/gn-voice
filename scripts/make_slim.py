#!/usr/bin/env python3
"""fingerprint-slim.json 생성기 (빌드타임) — 런타임 검증 밴드의 단일 재현 경로.

핵심 설계: 밴드를 fingerprint.py(kiwipiepy) 수치에서 베끼지 않고,
**런타임 verify_style.py와 동일한 정규식 계측기**로 코퍼스 문서별 지표를
직접 재서 p10/p50/p90을 산출한다. 빌드(kiwi) vs 런타임(regex) 계측기
불일치로 ±slack 땜빵하던 구조적 오차를 제거하기 위함(2026-07-02 감사 결함 #3).

장르 축은 3축 재분류(채널×길이) 기준: biz는 biz-s(threads)/biz-l(brunch)로
분리, reply 신설, essay/lecture는 brunch 셀 전용.

사용: ~/.venvs/gn/bin/python scripts/make_slim.py
(fingerprint.py를 import하므로 kiwipiepy가 있는 venv 필요 — 코퍼스 로더 재사용 목적)
"""
import importlib.util
import json
import statistics
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "gn-voice"
if not SKILL.exists():
    SKILL = ROOT  # 공개 레포 레이아웃 — 스킬(SKILL.md·references/)이 저장소 루트
OUT = SKILL / "references" / "fingerprint-slim.json"
FPGN = ROOT / "analysis" / "quant" / "fingerprint-gn.json"

sys.path.insert(0, str(ROOT / "scripts"))
import fingerprint as fp  # noqa: E402  (load_gn_docs 재사용 — kiwi 로드됨, 빌드타임 전용)

_spec = importlib.util.spec_from_file_location("verify_style", SKILL / "scripts" / "verify_style.py")
vs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vs)

# 장르 → (fingerprint 셀 이름, 문서 필터). 셀 이름은 line_rhythm 복사용.
GENRES = {
    "chat":   ("source_genre:threads/chat",   lambda d: d["source"] == "threads" and d["genre"] == "chat"),
    "reply":  ("reply",                        lambda d: d["source"] == "threads-reply"),
    "essay":  ("source_genre:brunch/essay",    lambda d: d["source"] == "brunch" and d["genre"] == "essay"),
    "lecture": ("source_genre:brunch/lecture", lambda d: d["source"] == "brunch" and d["genre"] == "lecture"),
    "biz-s":  ("source_genre:threads/biz",     lambda d: d["source"] == "threads" and d["genre"] == "biz"),
    "biz-l":  ("source_genre:brunch/biz",      lambda d: d["source"] == "brunch" and d["genre"] == "biz"),
    "column": ("source_genre:brunch/column",   lambda d: d["source"] == "brunch" and d["genre"] == "column"),
}

MIN_BAND_N = 10  # 미만이면 direction_only (verify_style은 p10 없는 지표를 검사하지 않음)


def pctl(vals, p):
    return fp.pctl(vals, p)


def agg(values, banded):
    values = [v for v in values if v is not None]
    if not values:
        return None
    out = {"mean": round(statistics.mean(values), 3)}
    if banded:
        out["p10"] = round(pctl(values, 10), 3)
        out["p90"] = round(pctl(values, 90), 3)
    return out


def main():
    docs = fp.load_gn_docs()
    fpgn = json.loads(FPGN.read_text(encoding="utf-8"))
    genres_out = {}
    for genre, (cell_name, pred) in GENRES.items():
        grp = [d for d in docs if pred(d)]
        if not grp:
            print(f"WARN: {genre} 문서 0건 — 건너뜀", file=sys.stderr)
            continue
        n = len(grp)
        banded = n >= MIN_BAND_N
        per_doc = [vs.compute(d["text"]) for d in grp]
        per_doc_sm = [vs.smoothness(d["text"]) for d in grp]
        metric_keys = per_doc[0].keys()
        metrics = {}
        for k in metric_keys:
            a = agg([m[k] for m in per_doc], banded)
            if a is not None:
                metrics[k] = a
        smooth = {}
        for k in ("ending_entropy", "sent_len_cv", "line_len_cv"):
            vals = [m[k] for m in per_doc_sm if k in m]
            if len(vals) >= 4:
                smooth[k] = {
                    "p10": round(pctl(vals, 10), 3),
                    "p50": round(pctl(vals, 50), 3),
                    "p90": round(pctl(vals, 90), 3),
                    "n": len(vals),
                }
        cell = fpgn["cells"].get(cell_name) or {}
        genres_out[genre] = {
            "n": n,
            "range_mode": "p10p90" if banded else "direction_only",
            "source_cell": cell_name,
            "metrics": metrics,
            "line_rhythm": cell.get("line_rhythm_by_channel", {}),
            "smoothness": smooth,
        }
    out = {
        "meta": {
            "built": date.today().isoformat(),
            "generator": "scripts/make_slim.py",
            "note": (
                "런타임 검증 전용. 밴드는 verify_style.py와 동일한 정규식 계측기로 "
                "코퍼스 문서별 재계산한 값 — kiwi 기반 fingerprint-gn.json과 절대값이 "
                "다른 것이 정상(계측기 통일이 목적). reg_eumseum_ratio는 음슴체 근사. "
                "n<10 장르는 direction_only(범위 fail 없음)."
            ),
            "must_zero": [
                "kh_density_per1k", "elongation_per1k",
                "bold_density_per1k", "heading_density_per1k",
            ],
            "smoothness_note": (
                "윤문티 방지: ending_entropy·sent_len_cv·line_len_cv가 p10 미만이면 "
                "'너무 매끈' 위반(하한 검사). cycle-1 P0 반영."
            ),
        },
        "genres": genres_out,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    summary = {g: (v["n"], v["range_mode"]) for g, v in genres_out.items()}
    print(f"OK: wrote {OUT} — {summary}")


if __name__ == "__main__":
    main()
