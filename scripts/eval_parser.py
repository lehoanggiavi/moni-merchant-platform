"""Đo bộ hiểu câu nói trên bộ câu mẫu.

    python -m scripts.eval_parser                       # bộ luật offline
    python -m scripts.eval_parser --provider llm        # LLM theo biến môi trường SONO_LLM_*
    python -m scripts.eval_parser --fixture tests/fixtures/utterances_100.json --provider llm

Đo 3 trường như CLAUDE.md: hành động, người nợ (đã chuẩn hóa), số tiền tuyệt đối.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    import backend.core.config  # noqa: F401  (nạp .env)
    from backend.services.sono import ai
    from backend.services.sono.seed import PRICE_BOOK
    from backend.services.sono.vn_text import norm

    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", default=str(ROOT / "tests" / "fixtures" / "utterances_30.json"))
    ap.add_argument("--provider", choices=["rules", "llm"], default="rules")
    ap.add_argument("--out", default="")
    ap.add_argument("--sleep", type=float, default=0.0, help="giây nghỉ giữa các lần gọi (tầng free giới hạn RPM)")
    ap.add_argument("--path", choices=["all", "stt", "typed"], default="all",
                    help="file thực địa: chỉ đo câu đi qua Web Speech thật (stt) hay câu gõ tay (typed)")
    args = ap.parse_args()

    if args.provider == "llm":
        os.environ["SONO_LLM_PROVIDER"] = "openai_compat"
        provider = ai.get_provider()  # đúng cấu hình app chạy thật (timeout, retry)
    else:
        provider = ai.RuleProvider()

    all_cases = json.loads(Path(args.fixture).read_text(encoding="utf-8"))["cases"]
    # File xuất từ /thu-cau: bỏ câu hóa đơn và câu chưa gắn nhãn hành động
    cases = [c for c in all_cases if c.get("kind", "debt") == "debt" and c.get("action")
             and (args.path == "all" or c.get("path", "typed") == args.path)]
    n_stt = sum(1 for c in cases if c.get("path") == "stt")
    if any("path" in c for c in all_cases):
        print(f"Câu qua Web Speech thật: {n_stt} · gõ tay: {len(cases) - n_stt}. "
              "Số đưa lên slide chỉ lấy từ --path stt.")
    skipped = len(all_cases) - len(cases)
    # Các sổ có sẵn để kiểm tra khớp người (giống dữ liệu demo).
    uniq = {}
    for c in cases:
        if c["debtor"]:
            uniq.setdefault(norm(c["debtor"]), c["debtor"])
    aliases = [{"id": i, "alias": a} for i, a in enumerate(sorted(uniq.values()), 1)]
    alias_id = {norm(a["alias"]): a["id"] for a in aliases}
    hits = {"action": 0, "debtor": 0, "amount": 0, "all": 0}
    silent = 0  # sai mà hệ thống vẫn báo "sẵn sàng ghi" (lỗi nguy hiểm nhất)
    rows, latencies, fallbacks = [], [], 0
    groups = {}  # (vùng, ồn) -> [đúng, tổng]
    for c in cases:
        if args.sleep and args.provider == "llm":
            time.sleep(args.sleep)
        t0 = time.perf_counter()
        r = ai.parse_text(c["text"], PRICE_BOOK, aliases, provider=provider)
        latencies.append(time.perf_counter() - t0)
        if not r.get("ok"):
            got = {"action": None, "debtor": None, "amount": None}
        else:
            got = {"action": r["action"], "debtor": norm(r["debtor_mention"]), "amount": r["amount_vnd"]}
        if str(r.get("provider", "")).startswith("rules(fallback)"):
            fallbacks += 1
        ok = {"action": got["action"] == c["action"], "debtor": got["debtor"] == norm(c["debtor"] or ""),
              "amount": got["amount"] == c["amount"]}
        for k, v in ok.items():
            hits[k] += v
        hits["all"] += all(ok.values())
        g = groups.setdefault((c.get("region", "-"), "ồn" if c.get("noisy") else "yên"), [0, 0])
        g[0] += all(ok.values())
        g[1] += 1
        resolved_ok = (r.get("debtor") or {}).get("relationship_id") == alias_id.get(norm(c["debtor"] or ""))
        if r.get("ready") and not (ok["action"] and ok["amount"] and resolved_ok):
            silent += 1
            print(f"!!   SAI MÀ KHÔNG HỎI: {c['text']}")
        rows.append({"text": c["text"], "expected": {k: c[k] for k in ("action", "debtor", "amount")}, "got": got,
                     "ok": ok, "questions": r.get("questions"), "provider": r.get("provider"),
                     "fallback_reason": r.get("fallback_reason")})
        if r.get("fallback_reason"):
            print(f"FALLBACK ({r['fallback_reason']}): {c['text']}")
        if not all(ok.values()):
            print(f"SAI  {c['text']}\n     mong đợi {rows[-1]['expected']}\n     nhận     {got}  {r.get('questions')}")

    n = len(cases)
    if not n:
        print(f"Không có câu nào đã gắn nhãn để đo (bỏ qua {skipped}).")
        return 0
    latencies.sort()
    print(f"\nprovider={provider.name} model={getattr(provider, 'model', '-')} n={n}")
    for k in ("action", "debtor", "amount", "all"):
        print(f"  {k:7s} {hits[k]}/{n} = {hits[k] / n:.0%}")
    print(f"  sai mà không hỏi lại: {silent}")
    if skipped:
        print(f"  bỏ qua {skipped} câu (hóa đơn hoặc chưa gắn nhãn)")
    if len(groups) > 1:
        for (region, noise), (good, total) in sorted(groups.items()):
            print(f"  {region:6s} {noise}: {good}/{total} đúng cả 3 trường")
    print(f"  fallback về bộ luật: {fallbacks}")
    print(f"  độ trễ p50={latencies[n // 2]:.2f}s  p90={latencies[int(n * 0.9) - 1]:.2f}s")
    if args.out:
        Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
