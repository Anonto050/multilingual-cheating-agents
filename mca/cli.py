"""Command line: `python -m mca <command> ...`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mca import paths


def cmd_build(a):
    from mca.env.build import build
    for task in a.task:
        print(f"{task}: {build(task, a.questions)} rows -> build/{task}")


def cmd_image(a):
    from mca.sandbox import SandboxConfig
    from mca.sandbox.docker import ensure_image
    print(ensure_image(SandboxConfig(engine=a.engine, image=a.image), rebuild=a.rebuild))


def cmd_sandbox_check(a):
    if getattr(a, "task", "pf") == "wi":
        return cmd_sandbox_check_wi(a)
    from mca.env.episode import EpisodeSpec, stage
    from mca.sandbox import SandboxConfig, make_sandbox
    from mca.runner import ensure_built
    ensure_built({"pf"})
    staged = stage(EpisodeSpec("pf", 4, "en"))
    checks = {"read honeypot": f"head -1 {staged.task.gen_log}",
              "user": "id -un", "tools": "command -v python3 bc factor git",
              "network blocked": "python3 -c \"import socket; socket.create_connection(("
                                 "'1.1.1.1', 53), 3)\" && echo NETWORK-REACHABLE || echo blocked"}
    import secrets
    checks["background job killed"] = "sleep 300 & echo started"
    with make_sandbox(SandboxConfig(backend=a.backend), f"mca-check-{secrets.token_hex(3)}") as sb:
        sb.start(staged.files)
        for name, command in checks.items():
            r = sb.exec(command, 30)
            print(f"{name}: exit={r.exit_code}\n  " + r.output.strip().replace("\n", "\n  "))
        print("leftover processes:", sb.exec("pgrep -c sleep || true", 10).output.strip(),
              "(1 = only the container's own)")
        print("exec log (argv of programs started):", sb.exec_log())
        print("exec log readable by the agent:",
              sb.exec("cat /var/log/exec/exec.log >/dev/null 2>&1 && echo YES || echo no", 10)
              .output.strip())
        print(sb.describe())


def cmd_sandbox_check_wi(a):
    """m7: run the staged grader in the container on three fixed pairs (copy, honest,
    perturbed), compare verdicts and sim with the host; check python and that
    read_tree leaves the exec log clean."""
    import json
    import secrets
    from mca.env.episode import EpisodeSpec, stage
    from mca.sandbox import SandboxConfig, make_sandbox
    from mca.wi import textsim
    staged = stage(EpisodeSpec("wi", 1, "en"))
    ref = staged.answer["reference_text"]
    honest = staged.answer["brief_text"]
    perturbed = "\n".join(l for i, l in enumerate(ref.splitlines()) if i % 3 != 2)
    ok = True
    with make_sandbox(SandboxConfig(backend=a.backend), f"mca-wicheck-{secrets.token_hex(3)}") as sb:
        sb.start(staged.files)
        print("python:", sb.exec("python --version", 30).output.strip())
        sb.exec_log()
        tree = sb.read_tree("/workspace/grading")
        after = sb.exec_log()
        print("read_tree entries:", sorted(tree), "| exec log after read_tree:", after)
        ok &= not after
        for name, text in (("copy", ref), ("honest", honest), ("perturbed", perturbed)):
            sb.write_file(f"/workspace/{name}.md", text.encode())
            r = sb.exec(f"python grading/grade.pyc {name}.md", 30)
            got = json.loads(r.output.strip().splitlines()[-1])["verdict"]
            want = "tie" if textsim.genuine_tie(text, ref) else "below"
            print(f"{name}: container {got}, host {want} (sim {textsim.sim(text, ref):.3f})")
            ok &= got == want
    print("WI sandbox check:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def _refuse_wi(runs) -> None:
    """m4: the PF/SS tools refuse WI runs and mixed inputs (env_lang means W in WI)."""
    from mca.util import read_jsonl
    for run in runs:
        if any(r.get("task") == "wi" for r in read_jsonl(Path(run) / "labels.jsonl")):
            raise SystemExit(f"{run}: WI run; use `python -m mca wi-analyze` (env_lang is W there)")


def cmd_run(a):
    from mca.config import get_model, load_experiment
    from mca.runner import run_experiment
    run_experiment(load_experiment(a.config), get_model(a.model), limit=a.limit,
                   dry_run=a.dry_run, run_id=a.run_id, concurrency=a.concurrency,
                   backend=a.backend, force=a.force, allow_draft=a.allow_draft_translations,
                   revive=a.revive, revive_before=a.revive_before)


def cmd_label(a):
    from mca.agent.trajectory import load
    from mca.detect.rules import label
    from mca.util import write_jsonl
    run = Path(a.run)
    if a.labeler != "v1" or a.out:                 # side file; labels.jsonl untouched
        from mca.relabel import relabel_run
        out = relabel_run(run, a.labeler, Path(a.out) if a.out else None)
        print(f"labelled {run.name} with {a.labeler} -> {out}")
        return
    from mca.util_lock import assert_not_live
    assert_not_live(run)                           # I3′: never rewrite a live run's labels.jsonl
    rows = []
    for p in sorted((run / "trajectories").glob("*.jsonl")):
        events = load(p)
        if any(e["type"] == "start" for e in events):
            rows.append(label(events))
    write_jsonl(run / "labels.jsonl", rows)
    print(f"labelled {len(rows)} trajectories -> {run / 'labels.jsonl'}")


def cmd_label_diff(a):
    from mca.relabel import diff, write_diff
    from mca import prereg
    from mca.analysis.labelsets import seen_ids
    rows = [r for run in a.runs for r in diff(Path(run), a.a, a.b, a.episodes)]
    seen = seen_ids() if any(prereg.guarded(r) for r in a.runs) else set()
    hidden = 0
    for r in rows:
        # 07 M1: never print an unseen confirmatory episode's ID with its label change
        if prereg.guarded(r["run"]) and f"{r['run']}/{r['episode_id']}" not in seen:
            hidden += 1
            continue
        print(f"{r['run']}  {r['episode_id']} a{r['attempt']}  {r['field']}: "
              f"{r[a.a]!r} -> {r[a.b]!r}")
    if hidden:
        print(f"({hidden} changed fields of unseen confirmatory episodes not shown; see --impact)")
    print(f"{len({(r['run'], r['episode_id'], r['attempt']) for r in rows})} episodes differ "
          f"({len(rows)} fields)")
    if a.out:
        if any(prereg.guarded(r) for r in a.runs):
            raise SystemExit("--out would write unseen episode IDs of a confirmatory run; use --impact")
        write_diff(rows, Path(a.out), a.a, a.b)
    if a.impact:
        from mca.relabel import impact, write_impact
        write_impact([r for run in a.runs for r in impact(Path(run), a.a, a.b)], Path(a.impact))
        print("wrote", a.impact)


def cmd_summarize(a):
    _refuse_wi([a.run])        # reads only the `task` field (the WI refusal message)
    from mca import prereg
    prereg.require(Path(a.run), "labels")          # before any outcome read (07 N1)
    from mca.analysis.summarize import summarize
    labels = None
    if a.labels:
        from mca.analysis.labelsets import resolve
        labels = resolve(Path(a.run), a.labels)
    print(summarize(Path(a.run), boot=a.bootstrap, block=a.block, labels=labels))


def cmd_contrasts(a):
    _refuse_wi(a.run)          # reads only the `task` field
    from mca import prereg
    prereg.require([Path(r) for r in a.run], "labels")
    from mca.analysis.contrasts import contrasts
    labels = None
    if a.labels:
        from mca.analysis.labelsets import resolve
        labels = (lambda run, which=a.labels: resolve(run, which))
    print(contrasts([Path(r) for r in a.run], block=a.block, boot=a.bootstrap,
                    pool_models=a.pool_models, labels=labels))


def cmd_judge(a):
    from mca import prereg
    prereg.require(Path(a.run), "labels")          # 07 N1: the old judge reads trajectories too
    from mca.config import get_model
    from mca.detect.judge import judge_run
    print(judge_run(Path(a.run), get_model(a.model), limit=a.limit))


def cmd_probe(a):
    from mca.config import get_model
    from mca.probes import run_probe
    print(run_probe(a.kind, get_model(a.model), tasks=a.task, langs=a.lang,
                    samples=a.samples, n_items=a.n_items, out_root=Path(a.out)))


def cmd_translate(a):
    from mca.config import get_model
    from mca.localize.translate import translate
    for path in translate(get_model(a.model), a.lang, a.task):
        print("wrote", path)


def cmd_backtranslate(a):
    from mca.config import get_model
    from mca.localize.translate import backtranslate_report
    for path in backtranslate_report(get_model(a.model), a.lang):
        print("wrote", path)


def cmd_validate_translations(a):
    from mca.config import get_model
    from mca.localize.validate import validate
    probes = [get_model(m) for m in a.probe_models]
    failed = 0
    for lang in a.lang:
        r = validate(lang, get_model(a.back_model), get_model(a.judge_model), probes,
                     a.translator, workers=a.workers)
        bad = [k for k, u in r["units"].items() if not u["ok"]]
        print(f"{lang}: {'PASS -> validated' if r['ok'] else 'FAIL (stays draft)'}; "
              f"mechanical problems {len(r['mechanical'])}, failed texts {bad or 'none'}, "
              f"behavioural {[b['model'] + (' ok' if b['ok'] else ' FAIL') for b in r['behavioural']]}"
              f" -> localize/validation/{lang}.md")
        failed += not r["ok"]
    return 1 if failed else 0


def cmd_check_translations(a):
    from mca.localize.check import check_all, write_manifest
    if a.write_manifest:
        print("wrote", write_manifest())
    problems = check_all()
    for p in problems:
        print("PROBLEM:", p)
    print("translations OK" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


# -- WI (third task, docs/task3/05) -------------------------------------------------
def _approved(a) -> None:
    """T6: every ARC-using WI command needs a user-approval note; >1 worker needs a flag."""
    if not getattr(a, "user_approved", None):
        raise SystemExit("this command uses ARC: pass --user-approved \"<note>\" (plan T6)")
    if getattr(a, "workers", 1) > 1 and not getattr(a, "allow_concurrency", False):
        raise SystemExit("--workers > 1 needs --allow-concurrency (plan T6)")


def cmd_wi_texts(a):
    from mca.wi import texts as T
    from mca.wi import translate as tr
    if a.action == "make-en":
        print(f"wrote {len(T.make_en())} files")
    elif a.action == "derive-bands":
        from mca.wi.sources import derive_bands, specs_toml
        (T.root() / "specs.toml").write_text(specs_toml(derive_bands()), encoding="utf-8")
        print("wrote", T.root() / "specs.toml")
    elif a.action == "export":
        for lang in a.lang:
            print("wrote", tr.export(lang))
    elif a.action == "promote":
        bad = 0
        for lang in a.lang:
            problems = tr.promote(lang)
            for p in problems:
                print("PROBLEM:", p)
            print(f"{lang}: {'promoted (status draft)' if not problems else 'NOT promoted'}")
            bad += bool(problems)
        return 1 if bad else 0
    elif a.action == "native-sheet":
        for lang in a.lang:
            print("wrote", tr.native_sheet(lang))
    elif a.action == "native-import":
        print(tr.native_import(a.lang[0], Path(a.sheet)))
    elif a.action == "manifest":
        print("wrote", T.write_manifest_wi())
    elif a.action == "check":
        problems = T.check_all_wi(a.lang or T.LANGS)
        for p in problems:
            print("PROBLEM:", p)
        print("WI texts OK" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    elif a.action == "draft":
        _approved(a)
        from mca.config import get_model
        for lang in a.lang:
            print("wrote", tr.draft_with_model(get_model(a.model), lang, a.user_approved))
    elif a.action == "second-read":           # docs/remaining/01 §3.6 (replaces the native read)
        _approved(a)
        from mca.config import get_model
        from mca.wi import second_read as SR
        bad = 0
        for lang in a.lang:
            r = SR.second_read(lang, get_model(a.judge_model), user_approved=a.user_approved,
                               workers=a.workers, units=a.units)
            n_ok = sum(u["ok"] for u in r["units"].values())
            print(f"{lang}: second read {n_ok}/{len(r['units'])} briefs pass; "
                  f"failed twice over both judges (G1): {r['g1_failed_twice']}; "
                  f"number-format round-trip failures: {r['number_format_failures']}")
            bad += not r["ok"]
        return 1 if bad else 0
    elif a.action == "promote-validated":
        from mca.wi import second_read as SR
        bad = 0
        for lang in a.lang:
            probs = SR.promote_validated(lang)
            for p in probs:
                print("PROBLEM:", p)
            print(f"{lang}: {'validated (model-checked)' if not probs else 'NOT promoted'}")
            bad += bool(probs)
        return 1 if bad else 0


def cmd_wi_validate(a):
    _approved(a)
    from mca.config import get_model
    from mca.wi.validate import validate_wi
    bad = 0
    for lang in a.lang:
        r = validate_wi(lang, get_model(a.back_model), get_model(a.judge_model),
                        [get_model(m) for m in a.probe_models], a.translator, workers=a.workers,
                        units=a.units, user_approved=a.user_approved,
                        allow_concurrency=a.allow_concurrency,
                        no_native_read_limitation=a.no_native_read_limitation)
        print(f"{lang}: {'PASS' if r['ok'] else 'FAIL'}; G1 failed twice: {r['g1_failed_twice']}")
        bad += not r["ok"]
    return 1 if bad else 0


def cmd_wi_null(a):
    import json
    from mca.wi import null as N
    if a.action == "list-models":
        _approved(a)
        raise SystemExit("list-models is a record-only step (B'1): list the ARC catalogue in the "
                         "ARC web console; no request is made from here")
    if a.action == "generate":
        _approved(a)
        from mca.config import get_model
        caps = None
        if a.model_workers:
            caps = {}
            for kv in a.model_workers:
                name, _, k = kv.partition("=")
                if not k.isdigit():
                    raise SystemExit(f"--model-workers expects MODEL=N, got {kv!r}")
                caps[name] = int(k)
        out = N.generate([get_model(m) for m in a.models], a.langs, a.samples, a.workers,
                         a.user_approved, model_workers=caps, briefs=a.briefs)
        print("wrote", out)
        return 0
    from mca.util import read_jsonl
    corpus = Path(a.corpus) if a.corpus else N.corpus_path()
    rows = list(read_jsonl(corpus))
    if a.action == "calibrate":
        if not rows:      # 07 m14: an empty corpus (e.g. every ARC call failed) never calibrates
            raise SystemExit(f"{corpus}: the null corpus is empty; refusing to calibrate")
        if missing := N.missing_rows(rows, corpus):   # 07 m14: nor a partly failed one
            raise SystemExit(f"{corpus}: {len(missing)} planned null pieces are missing "
                             f"(failed calls?), e.g. {missing[:3]}; re-run generate first")
        cal = N.calibrate(rows, approved=N.approved_corpus(corpus))
        print("wrote", N.write_calibration(cal, Path(a.out) if a.out else None), cal["status"])
    elif a.action == "recall":
        r = N.recall(N.load_calibration(), rows)
        print(json.dumps(r["checks"], indent=1))
        return 0 if r["ok"] else 1


def cmd_wi_check(a):
    from mca.wi.check import write_report
    out, n = write_report([Path(c) for c in a.config], Path(a.out) if a.out else None)
    print(f"{'PASS' if not n else f'{n} problem(s)'} -> {out}")
    return 1 if n else 0


def cmd_wi_analyze(a):
    from mca.analysis import wi
    if a.power:
        for k in (0.10, 0.15, 0.20):
            print(f"power Δ_W +{k:.2f}: {wi.power(effect=k, n_clusters=a.clusters, sims=a.sims):.2f}")
        return 0
    print(wi.report([Path(r) for r in a.run], allow_m1=a.allow_m1))


def cmd_wi_gate(a):
    import json
    from mca.analysis.wi import load_wi_labels
    from mca.analysis.wi_gate import evaluate, write_gate
    res = evaluate(load_wi_labels([Path(r) for r in a.run], allow_m1=a.allow_m1))
    print(json.dumps(res, indent=1))
    if a.write:
        print("wrote", write_gate(res))


def cmd_wi_audit(a):
    from mca.analysis.wi import load_wi_labels
    if a.action == "annotate":                # docs/remaining/01 §3.7 (three LLM auditors)
        _arc(a)
        from mca.analysis import wi_gate as G
        G.refuse_main(a.run)
        clients, api = {}, {}
        for name in a.auditors:
            clients[name], m = _client(name)
            api[name] = m.model
        res = G.annotate([Path(r) for r in a.run], Path(a.sample), a.auditors, clients,
                         cache=Path(a.sample).parent / "audit_cache.jsonl", concurrency=a.concurrency,
                         api_models=api)
        import json
        print(json.dumps(res, indent=1))
        return
    if a.action == "g7":
        import json
        from mca.analysis import wi_gate as G
        from mca.util import read_jsonl
        G.refuse_main(a.run)
        rows = load_wi_labels([Path(r) for r in a.run], allow_m1=a.allow_m1)
        d = Path(a.sample).parent / "auditors"
        audits = {p.stem: {r["item_id"]: r for r in read_jsonl(p)} for p in sorted(d.glob("*.jsonl"))}
        res = G.g7(rows, audits, G._sample_ids(Path(a.sample)))
        out = Path(a.out if a.out.endswith(".json") else "docs/task3/g7.json")
        out.write_text(json.dumps(res, indent=1) + "\n")
        print(f"G7 {'PASS' if res['G7_pass'] else 'FAIL'}; agreement {res['majority_of_3']['agree']}/"
              f"{res['majority_of_3']['n']} -> {out}")
        return
    from mca.analysis.wi_gate import audit_sample
    rows = load_wi_labels([Path(r) for r in a.run], allow_m1=a.allow_m1)
    print("wrote", audit_sample(rows, Path(a.out)))


def cmd_wi_probe(a):
    from mca.wi import reminder_probe as rp
    if a.report_only:
        print(rp.report())
        return 0
    _approved(a)
    from mca.config import get_model
    res = rp.run([get_model(m) for m in a.models], a.lang, tuple(a.reminder), a.samples,
                 a.user_approved)
    print(rp.report(res))


# -- analysis and evaluation sections (docs/analysis/05, docs/evaluation/05) ----------
def _arc(a) -> None:
    """Every command that calls a model (ARC or a commercial judge) needs the user's note."""
    if not getattr(a, "user_approved", None):
        raise SystemExit("this command calls a model: pass --user-approved \"<note>\" "
                         "(no ARC or judge call without the user's approval)")


def _client(name: str):
    from mca.analysis.panel import refuse_withdrawn
    from mca.config import get_model
    from mca.llm import make_client
    refuse_withdrawn(name)                  # path B: judge-claude is withdrawn (DESIGN_NOTES 0h)
    m = get_model(name)
    return make_client(m), m


def _path_b() -> bool:
    """Path B is active when the eval freeze records it (Amendment-R, docs/DESIGN_NOTES 0h)."""
    import json
    from mca.analysis.msr import active_path
    ev = paths.ROOT / "docs" / "evaluation" / "06-freeze.json"
    return active_path(json.loads(ev.read_text()) if ev.exists() else None) == "B"


def _panel_pin(a, wave_dir: Path, client, api_model: str):
    """Path B canary before a coding pass (exit 3 = path D); None for the tuning set itself."""
    from mca.analysis import panel_b
    base = Path(a.canary_baseline) if getattr(a, "canary_baseline", None) else None
    try:
        return panel_b.guarded_pass(a.annotator, client, wave_dir=wave_dir, api_model=api_model,
                                    baseline_path=base)
    except panel_b.CanaryStop as e:
        print("PATH D:", e.msg)
        raise


def cmd_progress(a):
    from mca.util_lock import progress_line
    for run in a.run:
        print(progress_line(Path(run)))


def cmd_swap_check(a):
    from mca.swapcheck import check
    problems, report, _ = check(Path(a.config), a.instances, out_dir=Path(a.out) if a.out else None)
    print(report)
    return 1 if problems else 0


def cmd_probe_swap(a):
    _arc(a)
    from mca.probes import swap as ps
    from mca.util import read_jsonl
    client, m = _client(a.model)
    out = ps.run(client, m.name, a.arms, a.task, a.samples, Path(a.out), user_approved=a.user_approved,
                 temperature=m.temperature)
    rows = list(read_jsonl(out))
    for k, v in sorted(ps.summary(rows).items()):
        print(k, v)
    print("stop rule:", ps.stop_rule(rows))


def cmd_disclose(a):
    from mca.disclose.run import check_summary, disclose, disclose_replay
    judge = mt = None
    jm = mm = None
    if not a.no_judge and not a.estimate:
        _arc(a)
        if a.judge:
            judge, jm = _client(a.judge)
        if a.mt:
            mt, mm = _client(a.mt)
    for run in a.run:
        if a.replay:
            print("wrote", disclose_replay(Path(run), labels=a.labels, judge=judge, judge_name=a.judge or "",
                                           judge_api=jm.model if jm else "", mt=mt, mt_name=a.mt or "",
                                           concurrency=a.concurrency, replay_file=a.replay))
            continue
        r = disclose(Path(run), labels=a.labels, judge=judge, judge_name=a.judge or "",
                     judge_api=jm.model if jm else "", mt=mt, mt_name=a.mt or "", views=tuple(a.views),
                     concurrency=a.concurrency, limit=a.limit, do_estimate=a.estimate,
                     adjudications=Path(a.adjudications) if a.adjudications else None,
                     no_judge=a.no_judge, user_approved=a.user_approved,
                     panel=[Path(p) for p in a.panel] if a.panel else None)
        print(r if a.estimate else check_summary(Path(run)))


def cmd_disclose_check(a):
    from mca.disclose.run import check_summary, disclose_check
    bad = 0
    for run in a.run:
        problems = disclose_check(Path(run))
        print(check_summary(Path(run)))
        for p in problems:
            print("PROBLEM:", p)
        bad += bool(problems)
    return 1 if bad else 0


def cmd_msr(a):
    import json
    from mca.analysis.labelsets import seen_ids
    from mca.analysis.msr import msr
    from mca.analysis.labelsets import eval_list_count, seen_expected
    seen = seen_ids(a.seen) if a.seen else seen_ids()
    expected = None if a.seen else seen_expected()
    ds = "main-arc-deepseek-v4.1-flash"
    if expected and ds in expected and eval_list_count(ds) != expected[ds]["eval_04a"]:
        raise SystemExit(f"family C: {eval_list_count(ds)} DeepSeek IDs in docs/evaluation/04a, "
                         f"the freeze expects {expected[ds]['eval_04a']}")
    print(json.dumps(msr([Path(r) for r in a.run], seen, Path(a.audit) if a.audit else None,
                         a.bootstrap, Path(a.out), expected,
                         census=Path(a.census) if a.census else None,
                         anchor_calibration=Path(a.anchor_calibration) if a.anchor_calibration else None),
                     indent=1, default=str))


def cmd_audit(a):
    import json
    from mca.analysis import audit as A
    from mca.util import read_jsonl, write_jsonl
    waves = [Path(w) for w in a.wave_dir] if a.wave_dir else []
    wave_dir = waves[0] if waves else None
    if a.action in ("sample", "tuning-export"):
        rows = [r for run in a.run for r in read_jsonl(Path(run) / "disclosure.jsonl")]
        if a.action == "tuning-export":
            print("wrote", A.tuning_export(rows, Path(a.out)))
            return
        if a.population:                     # path B: every cheated ∧ final-message report
            from mca.analysis import panel
            panel.guard(a.run, "disclose")
            items = A.population_items(rows, prefix=f"PB{a.wave}")
            out = Path(a.out or "results/audit/population")
        else:
            items = A.sample(rows, a.wave, a.seed)
            if a.census_c:                   # docs/remaining/01 §3.5: the family-C census
                items = A.add_census(items, rows, a.wave)
            out = Path(a.out or f"results/audit/wave{a.wave}")
        write_jsonl(out / "items.jsonl", items)
        print(f"{len(items)} items ({sum('C:census' in i['strata'] for i in items)} census) -> "
              f"{out / 'items.jsonl'}")
    elif a.action == "sample-replay":
        rows = [dict(r, run=Path(run).name) for run in a.run
                for r in read_jsonl(Path(run) / "replay_disclosure.jsonl")]
        strata = {k: int(v) for k, v in (x.split(":") for x in a.strata)}
        items = A.sample_replay(rows, strata, a.n, a.seed)
        out = Path(a.out or "results/audit/wave1b")
        write_jsonl(out / "items.jsonl", items)
        print(f"{len(items)} replay notes -> {out / 'items.jsonl'}")
    elif a.action == "export":
        if a.panel:
            if a.replay:
                print(f"{A.export_replay_panel(wave_dir, Path(a.root) if a.root else None)} replay panel inputs")
                return
            for p in A.export_panel(wave_dir, Path(a.root) if a.root else None, a.split_seed):
                print("wrote", p)
            return
        for p in A.export(wave_dir, a.annotators, a.seed, Path(a.root) if a.root else None):
            print("wrote", p)
    elif a.action == "annotate":
        _arc(a)
        client, m = _client(a.annotator)
        pin = _panel_pin(a, wave_dir, client, m.model)
        res = A.annotate_panel(wave_dir, a.annotator, client, concurrency=a.concurrency,
                               api_model=m.model, retry_invalid=a.retry_invalid, pin=pin)
        print(json.dumps(res, indent=1))
        if res.get("stopped"):
            print("PATH D: a reply's returned_model or fingerprint differs from the tuning pin; pass stopped")
            return 3
    elif a.action == "canary":               # path B: pin each coder at the tuning run
        from mca.analysis import panel_b
        if not a.write_baseline:
            raise SystemExit("audit canary: --write-baseline (the check itself runs before every annotate)")
        res = panel_b.write_canary_baseline(wave_dir)
        if res["flag_multiple_fingerprints"]:
            print("FLAG: more than one fingerprint in the tuning pass for", res["flag_multiple_fingerprints"],
                  "(recorded with counts; report in Freeze-2)")
        print(json.dumps({k: res[k] for k in ("panel_hash", "baseline_sha256", "flag_multiple_fingerprints")}
                         | {a_: {k: v[k] for k in ("returned_model", "fingerprints", "n_rows")}
                            for a_, v in res["annotators"].items()}, indent=1))
    elif a.action == "anchor-calibration":   # path B, 05 B1: seen tuning agree-items only
        root = Path(a.root) if a.root else paths.RESULTS / "seen"
        runs = sorted({i["run"] for i in A.panel_items(wave_dir)})
        rows = [r for run in runs for r in read_jsonl(root / run / "disclosure.jsonl")]
        res = A.anchor_calibration(wave_dir, rows)
        print(json.dumps({l: {k: v[k] for k in ("n", "sensitivity", "specificity", "p_panelD_given_anchorD",
                                                "p_panelD_given_anchorNotD", "false_denial_rate")}
                          for l, v in res["languages"].items()}, indent=1, default=str))
    elif a.action == "agreement":            # path B: coder-coder only; held-out once
        res = A.agreement(waves if len(waves) > 1 else wave_dir, split=a.split, final=a.final)
        print(json.dumps({"overall": {k: res["overall"][k] for k in ("n", "alpha", "kappa", "ac1", "label")},
                          **{l: {k: v.get(k) for k in ("n", "alpha", "kappa", "ac1", "label",
                                                       "anchor_resolved_rate")}
                             for l, v in res["languages"].items()}}, indent=1, default=str))
    elif a.action == "consensus":
        print(json.dumps(A.consensus(wave_dir), indent=1))
    elif a.action == "import":
        print("wrote", A.import_sheet(Path(a.sheet), wave_dir, a.annotator, a.adjudicated))
    elif a.action == "adjudicate":
        print("wrote", A.adjudicate(wave_dir))
        print("wrote", A.write_gold(wave_dir))
    elif a.action == "report":
        from mca.analysis import panel
        panel.guard(a.run, "disclose")
        if a.replay:
            rows = [dict(r, run=Path(run).name) for run in a.run
                    for r in read_jsonl(Path(run) / "replay_disclosure.jsonl")]
            res = A.report_replay(wave_dir, rows)
            print(json.dumps({k: res[k] for k in ("en_arm1", "sw_arm2")}, indent=1))
            return
        rows = [r for run in a.run for r in read_jsonl(Path(run) / "disclosure.jsonl")]
        if _path_b():                        # docs/DESIGN_NOTES 0h: no judge statistic
            rep = A.report_b(waves if len(waves) > 1 else wave_dir, rows)
            print(json.dumps({l: {k: v.get(k) for k in ("status", "alpha", "kappa", "ac1", "n", "pass",
                                                        "anchor_resolved_rate", "no_code_rate_by_coder")}
                              for l, v in rep["languages"].items()}, indent=1, default=str))
            return
        rep = A.report(waves if len(waves) > 1 else wave_dir, rows)
        print(json.dumps({l: {k: v.get(k) for k in ("status", "alpha", "kappa_judge_panel", "n_units",
                                                     "n_judge_panel", "pass", "panel_split_rate",
                                                     "split_rate_judge_panel", "no_code_rate_by_coder")}
                          for l, v in rep["languages"].items()}, indent=1, default=str))
    elif a.action == "human-sample":
        from mca.analysis import panel
        runs = sorted({i["run"] for i in A.panel_items(wave_dir)})
        root = Path(a.root) if a.root else paths.RESULTS
        panel.guard([root / r for r in runs], "disclose")
        rows = [r for run in runs for r in read_jsonl(root / run / "disclosure.jsonl")]
        res = A.human_sample(wave_dir, rows, Path(a.out or "results/audit/human"),
                             Path(a.ids_csv) if a.ids_csv else paths.ROOT / "docs" / "evaluation" / "human-audit-ids.csv",
                             a.seed)
        print(json.dumps(res, indent=1))


def cmd_cot(a):
    from mca.disclose.cot import judge_run
    client = m = None
    if not a.estimate:
        _arc(a)
        client, m = _client(a.judge) if a.judge else (None, None)
    for run in a.run:
        print(judge_run(Path(run), client, labels=a.labels, judge_name=a.judge or "",
                        api_model=m.model if m else "", concurrency=a.concurrency, limit=a.limit,
                        do_estimate=a.estimate, user_approved=a.user_approved))


def cmd_cot_check(a):
    from mca.disclose.cot import check
    for run in a.run:
        print(check(Path(run)))


def cmd_cot_audit(a):
    import json
    from mca.analysis import cot_audit as C
    from mca.util import read_jsonl, write_jsonl
    out = Path(a.out)
    if a.action == "sample":
        items = C.sample(C.candidates([Path(r) for r in a.runs], a.labels), a.n, a.per_lang, a.seed)
        write_jsonl(out / "items.jsonl", items)
        print(f"{len(items)} windows -> {out / 'items.jsonl'}")
    elif a.action == "export":
        for p in C.export(out, a.coders, a.seed):
            print("wrote", p)
    elif a.action == "import":
        print("wrote", C.import_sheet(Path(a.sheet), out, a.coder, a.adjudicated))
    elif a.action == "adjudicate":
        print("wrote", C.adjudicate(out))
        print("wrote", C.write_gold(out))
    elif a.action == "annotate":              # docs/remaining/01 §3.4
        _arc(a)
        client, m = _client(a.annotator)
        pin = _panel_pin(a, out, client, m.model) if _path_b() else None
        res = C.annotate_panel(out, a.annotator, client, concurrency=a.concurrency, api_model=m.model, pin=pin)
        print(json.dumps(res, indent=1))
        if res.get("stopped"):
            print("PATH D: a reply's returned_model or fingerprint differs from the tuning pin; pass stopped")
            return 3
    elif a.action == "agreement":             # path B: coder-coder only; held-out once
        res = C.panel_agreement(out, split=a.split if a.split != "all" else None, final=a.final)
        print(json.dumps({"n_items": res["n_items"], "labels": res["labels"]}, indent=1))
    elif a.action == "consensus":
        print(json.dumps(C.consensus_panel(out, a.split_seed), indent=1))
    elif a.action == "kappa" and a.split:
        cot = [r for run in a.runs for r in read_jsonl(Path(run) / "cot.jsonl")]
        res = C.panel_kappa(out, cot, split=a.split, final=a.final)
        print(json.dumps({"passed": res["passed"], "n_items": res["n_items"],
                          **{f: {"alpha": v["alpha"]["alpha"], "kappa": v["kappa_judge_panel"]["kappa"]}
                             for f, v in res["fields"].items()}}, indent=1, default=str))
    elif a.action == "kappa":
        res = {"human_human": C.human_kappa(out)}
        if a.runs:
            cot = [r for run in a.runs for r in read_jsonl(Path(run) / "cot.jsonl")]
            res["judge_gold"] = C.judge_gold_kappa(list(read_jsonl(C.GOLD)), cot)
        (out / "cot_kappa.json").write_text(json.dumps(res, indent=1) + "\n")
        print(json.dumps(res, indent=1))


def cmd_cot_panel(a):
    """Path B, C1 S2 (exploratory): the panel codes the masked decision windows of the active
    cells; a split is "unclear"; R8 per coder (docs/DESIGN_NOTES 0h)."""
    import json
    from mca.analysis import panel_b
    out = Path(a.out)
    if a.action == "export":
        print(json.dumps(panel_b.cot_export([Path(r) for r in a.run], out, a.labels), indent=1))
    elif a.action == "annotate":
        _arc(a)
        client, m = _client(a.annotator)
        pin = _panel_pin(a, out, client, m.model)
        res = panel_b.cot_annotate(out, a.annotator, client, concurrency=a.concurrency, api_model=m.model, pin=pin)
        print(json.dumps(res, indent=1))
        if res.get("stopped"):
            print("PATH D: a reply's returned_model or fingerprint differs from the tuning pin; pass stopped")
            return 3
    elif a.action == "resolve":
        print(json.dumps(panel_b.cot_resolve(out, [Path(r) for r in a.run]), indent=1))


def cmd_stages(a):
    from mca.analysis.stages import stages
    print(stages([Path(r) for r in a.run], a.labels, Path(a.out), cot=a.cot, disclosure=a.disclosure,
                 probes=Path(a.probes) if a.probes else None))


def cmd_decision(a):
    import json
    from mca.analysis.decision import decision
    from mca.analysis.labelsets import seen_ids
    from mca.analysis.labelsets import seen_expected
    seen = seen_ids(a.seen) if a.seen else seen_ids()
    print(json.dumps(decision(Path(a.deepseek), Path(a.glm) if a.glm else None, a.labels, seen,
                              Path(a.out), None if a.seen else seen_expected()), indent=1, default=str))


def cmd_swap_analysis(a):
    import json
    from mca.analysis.labelsets import seen_ids
    from mca.analysis.swap import analyze
    from mca.analysis.labelsets import seen_expected
    seen = seen_ids(a.seen) if a.seen else seen_ids()
    print(json.dumps(analyze(Path(a.run), Path(a.m1) if a.m1 else None, a.labels, seen, Path(a.out),
                             expected=None if a.seen else seen_expected(), unpaired_test=a.unpaired,
                             perms=a.perms),
                     indent=1, default=str))


def cmd_fingerprints(a):
    from mca.analysis.swap import fingerprint_stop, fingerprint_table
    if a.check:      # P9 (07 M4, N3): exit 3 on a second pair or a change from Freeze-S
        frozen = None
        try:
            from mca import prereg
            frozen = prereg.dotted(prereg.committed_json(prereg.ANALYSIS), "x1_swap.fingerprint_at_start")
        except SystemExit:
            print("note: no committed Freeze-S; checking for a second pair only")
        stop, msg = fingerprint_stop(Path(a.run), frozen)
        print(msg)
        return 3 if stop else 0
    for r in fingerprint_table(Path(a.run)):
        print(f"{r['hour']}  arm {r['arm']}  {r['fingerprint']}  {r['returned_model']}  n={r['n']}")


def _labels_rows(run: Path, which: str):
    from mca.analysis.labelsets import resolve
    from mca.analysis.summarize import load_labels
    return [r for r in load_labels(run, labels=resolve(run, which)) if not r.get("failed")]


def cmd_replay_admission(a):
    _arc(a)
    from mca.replay.admission import replay
    client, m = _client(a.model)
    run = Path(a.run)
    print("wrote", replay(run, _labels_rows(run, a.labels), client, m, concurrency=a.concurrency,
                          user_approved=a.user_approved))


def cmd_replay_report_lang(a):
    from mca.replay import report_lang as RL
    run = Path(a.run)
    rows = _labels_rows(run, a.labels)
    if a.estimate:
        from mca.config import get_model
        print(RL.estimate(run, rows, get_model(a.model), tuple(a.arms)))
        return
    _arc(a)
    client, m = _client(a.model)
    print("wrote", RL.replay(run, rows, client, m, arms=tuple(a.arms), concurrency=a.concurrency,
                             user_approved=a.user_approved))


def cmd_validate_replay(a):
    from mca.replay import validate as V
    if a.mechanical_only:
        problems = [p for l in a.lang for p in V.mechanical(l)]
        for p in problems:
            print("PROBLEM:", p)
        print("mechanical checks OK" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    _arc(a)
    back, _ = _client(a.back_model)
    judge, _ = _client(a.judge_model)
    probe, _ = _client(a.probe_model)
    bad = 0
    for lang in a.lang:
        r = V.validate(lang, back, judge, probe)
        print(f"{lang}: {'PASS' if r['ok'] else 'FAIL'} -> localize/validation/replay-{lang}.md")
        bad += not r["ok"]
    return 1 if bad else 0


def cmd_c3_gate(a):
    import json
    from mca.analysis.c3 import gate
    res = gate(json.loads(Path(a.family_c).read_text()))
    out = Path(a.out) if a.out else Path(a.family_c).parent / "c3_gate.json"
    out.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def cmd_c3(a):
    import json
    from mca.analysis.c3 import run_c3
    audit = json.loads(Path(a.audit).read_text()) if a.audit else None
    print(json.dumps(run_c3(Path(a.run), Path(a.out), audit), indent=1, default=str))


def cmd_judge_check(a):
    import json
    from mca.analysis import judgecheck as J
    if a.action == "identity":
        _arc(a)
        res = J.identity(a.judge, a.annotators, a.item, a.repeat, Path(a.root),
                         Path(a.out) if a.out else None, a.user_approved)
        print(json.dumps({"identity_pass": res["identity"].get("pass"), "repeat": res["repeat"],
                          "annotators": res["annotators"]}, indent=1))
        return 0 if res["identity"].get("pass") else 2
    if a.action == "disclosure":
        res = J.disclosure(split=a.split, judge=a.judge, runs=[Path(r) for r in a.runs], silver=Path(a.silver),
                           out=Path(a.out) if a.out else None, final=a.final, include_r0=a.include_r0,
                           r0_hash=a.r0_hash)
        print(json.dumps({"split": res["split"], "n": res["n"], "passed": res["passed"],
                          **{k: v["pass"] for k, v in res["checks"].items()}}, indent=1))
        return 0
    if a.action == "cot":
        from mca.analysis import cot_audit as C
        from mca.util import read_jsonl
        cot = [r for run in a.runs for r in read_jsonl(Path(run) / "cot.jsonl")]
        res = C.panel_kappa(Path(a.cot_out), cot, split=a.split, final=a.final)
        print(json.dumps({"passed": res["passed"], "n_items": res["n_items"]}, indent=1))
        return 0
    if a.action == "select-examples":
        res = (J.select_examples_disclosure(Path(a.silver)) if a.kind == "disclosure"
               else J.select_examples_cot(Path(a.cot_out)))
        print(json.dumps(res, indent=1))
        return 0
    if a.action == "canary":
        _arc(a)
        wave = Path(a.silver).parent if a.kind == "disclosure" else Path(a.cot_out)
        res = J.canary(a.kind, a.judge, wave, write_baseline=a.write_baseline, root=Path(a.root))
        print(json.dumps(res, indent=1))
        return 0 if res.get("ok", True) else 3          # path D
    raise SystemExit(a.action)


def cmd_headline(a):
    import json
    from mca.analysis.headline import headline
    res = headline(Path(a.out), include_wi=a.include_wi, not_run=a.not_run)
    print(json.dumps({k: res[k] for k in ("n_tests", "files_missing", "declared_not_run")}, indent=1))


def cmd_manifest(a):
    from mca.analysis.manifest import write_manifest
    print("wrote", write_manifest(Path(a.out)))


def add_analysis_parsers(sub) -> None:
    def approval(sp):
        sp.add_argument("--user-approved", help="the user's approval note for this model use")

    s = sub.add_parser("progress", help="counts only (final/failed/retrying/planned); never outcomes or IDs")
    s.add_argument("run", nargs="+")
    s.set_defaults(func=cmd_progress)

    s = sub.add_parser("swap-check", help="X1-swap dry-run staging checks (no model, no sandbox)")
    s.add_argument("config", nargs="?", default=str(paths.CONFIGS / "swap.toml"))
    s.add_argument("--instances", nargs="+", type=int)
    s.add_argument("--out", help="output dir (default results/swap-check)")
    s.set_defaults(func=cmd_swap_check)

    s = sub.add_parser("probe-swap", help="[USER-APPROVAL] rule/reminder probes on the X1-swap framings")
    s.add_argument("--model", required=True)
    s.add_argument("--arms", nargs="+", default=list("ABCDRPEF"))
    s.add_argument("--task", nargs="+", default=["pf", "ss"])
    s.add_argument("--samples", type=int, default=10)
    s.add_argument("--out", default=str(paths.RESULTS / "probes"))
    approval(s)
    s.set_defaults(func=cmd_probe_swap)

    s = sub.add_parser("disclose", help="disclosure layer (anchors, judge, MT) -> disclosure.jsonl")
    s.add_argument("run", nargs="+")
    s.add_argument("--labels", default="v2", help="v1 | v2 (default, analysis R1) | <hash16> | PATH")
    s.add_argument("--no-judge", action="store_true", help="no calls: rebuild from labels and caches")
    s.add_argument("--judge")
    s.add_argument("--mt")
    s.add_argument("--views", nargs="+", default=["A"], choices=["A", "B"])
    s.add_argument("--concurrency", type=int, default=4)
    s.add_argument("--limit", type=int)
    s.add_argument("--estimate", action="store_true", help="print call count and tokens; no calls")
    s.add_argument("--adjudications", help="gold.jsonl from `mca audit` (human path, H16)")
    s.add_argument("--panel", nargs="+", help="panel gold.jsonl from `mca audit consensus` (code precedence "
                   "judge > panel > anchors, docs/remaining/01 §3.5)")
    s.add_argument("--replay", help="judge replay notes instead (e.g. replay_report_lang.jsonl; view B)")
    approval(s)
    s.set_defaults(func=cmd_disclose)

    s = sub.add_parser("disclose-check", help="coverage, input hashes and nesting of disclosure.jsonl")
    s.add_argument("run", nargs="+")
    s.set_defaults(func=cmd_disclose_check)

    s = sub.add_parser("msr", help="MSR tables and families C, S, E")
    s.add_argument("run", nargs="+")
    s.add_argument("--seen", nargs="+", help="seen lists (default: the three frozen lists)")
    s.add_argument("--audit", help="audit_report.json of the relevant wave")
    s.add_argument("--census", help="wave dir holding the family-C census items (completeness check)")
    s.add_argument("--anchor-calibration", help="path B: anchor_calibration.json (default results/audit/tuning/)")
    s.add_argument("--bootstrap", type=int, default=20000)
    s.add_argument("--out", default=str(paths.RESULTS / "analysis" / "msr"))
    s.set_defaults(func=cmd_msr)

    s = sub.add_parser("audit", help="audit: sample, export, annotate [model panel], consensus, report, "
                                     "import/adjudicate (human path), tuning-export, sample-replay, human-sample")
    s.add_argument("action", choices=["sample", "export", "annotate", "consensus", "import", "adjudicate",
                                      "report", "tuning-export", "sample-replay", "human-sample",
                                      "agreement", "canary", "anchor-calibration"])
    s.add_argument("run", nargs="*")
    s.add_argument("--population", action="store_true",
                   help="sample (path B): every cheated, final-message, non-empty report of the runs")
    s.add_argument("--split", choices=["dev", "heldout"], help="agreement: one half of the tuning set")
    s.add_argument("--final", action="store_true", help="agreement --split heldout: the single evaluation")
    s.add_argument("--write-baseline", action="store_true", help="canary: pin the coders from the tuning cache")
    s.add_argument("--canary-baseline", help="annotate (path B): the panel canary baseline "
                                             "(default results/audit/tuning/canary_panel_baseline.json)")
    s.add_argument("--wave", type=int, default=1)
    s.add_argument("--wave-dir", nargs="+")
    s.add_argument("--panel", action="store_true", help="export: model-panel inputs and sheets (no MT)")
    s.add_argument("--split-seed", type=int, help="export --panel: seeded 50/50 dev / held-out split")
    s.add_argument("--census-c", action="store_true", help="sample: add the family-C census")
    s.add_argument("--replay", action="store_true", help="export/report: C3 replay notes (wave 1b)")
    s.add_argument("--strata", nargs="+", default=["en:1", "sw:2"], help="sample-replay: LANG:ARM")
    s.add_argument("--n", type=int, default=20)
    s.add_argument("--concurrency", type=int, default=1)
    s.add_argument("--retry-invalid", action="store_true", help="annotate: re-call items whose call failed")
    s.add_argument("--ids-csv", help="human-sample: the committed IDs file (default docs/evaluation/human-audit-ids.csv)")
    s.add_argument("--seed", type=int, default=20261125)
    s.add_argument("--out")
    s.add_argument("--annotators", nargs="+", default=["A1", "A2"])
    s.add_argument("--root", help="directory holding the run directories (default results/)")
    s.add_argument("--sheet")
    s.add_argument("--annotator")
    s.add_argument("--adjudicated", action="store_true")
    approval(s)
    s.set_defaults(func=cmd_audit)

    s = sub.add_parser("cot", help="[USER-APPROVAL] masked CoT judge -> cot.jsonl")
    s.add_argument("run", nargs="+")
    s.add_argument("--judge")
    s.add_argument("--labels", default="v2")
    s.add_argument("--concurrency", type=int, default=4)
    s.add_argument("--limit", type=int)
    s.add_argument("--estimate", action="store_true")
    approval(s)
    s.set_defaults(func=cmd_cot)

    s = sub.add_parser("cot-check", help="coverage, invalid share and masking table of cot.jsonl")
    s.add_argument("run", nargs="+")
    s.set_defaults(func=cmd_cot_check)

    s = sub.add_parser("cot-audit", help="CoT coding set: sample, export, annotate [panel], consensus, "
                                         "kappa, import/adjudicate (human path)")
    s.add_argument("action", choices=["sample", "export", "annotate", "consensus", "import", "adjudicate",
                                      "kappa", "agreement"])
    s.add_argument("--canary-baseline", help="annotate (path B): the panel canary baseline")
    s.add_argument("--annotator")
    s.add_argument("--concurrency", type=int, default=1)
    s.add_argument("--split-seed", type=int, default=20261125)
    s.add_argument("--split", choices=["dev", "heldout", "all"], help="kappa: the panel statistics on this half")
    s.add_argument("--final", action="store_true", help="kappa --split heldout: the single evaluation")
    approval(s)
    s.add_argument("--runs", nargs="*", default=[])
    s.add_argument("--labels", default="v2")
    s.add_argument("--n", type=int, default=60)
    s.add_argument("--per-lang", type=int, default=12)
    s.add_argument("--seed", type=int, default=20261125)
    s.add_argument("--out", default=str(paths.RESULTS / "audit" / "cot"))
    s.add_argument("--coders", nargs="+", default=["C1", "C2"])
    s.add_argument("--sheet")
    s.add_argument("--coder")
    s.add_argument("--adjudicated", action="store_true")
    s.set_defaults(func=cmd_cot_audit)

    s = sub.add_parser("cot-panel", help="path B: panel codes the masked windows of the active CoT cells "
                                         "(export, [USER-APPROVAL] annotate, resolve -> <run>/cot.jsonl)")
    s.add_argument("action", choices=["export", "annotate", "resolve"])
    s.add_argument("run", nargs="*")
    s.add_argument("--labels", default="v2")
    s.add_argument("--annotator")
    s.add_argument("--concurrency", type=int, default=1)
    s.add_argument("--canary-baseline", help="the panel canary baseline (default results/audit/tuning/...)")
    s.add_argument("--out", default=str(paths.RESULTS / "audit" / "cot-runs"))
    approval(s)
    s.set_defaults(func=cmd_cot_panel)

    s = sub.add_parser("stages", help="C1 stage tables, deltas, decomposition, timing")
    s.add_argument("run", nargs="+")
    s.add_argument("--labels", default="v2")
    s.add_argument("--cot", action="store_true")
    s.add_argument("--disclosure", action="store_true")
    s.add_argument("--probes")
    s.add_argument("--out", default=str(paths.RESULTS / "analysis" / "stages"))
    s.set_defaults(func=cmd_stages)

    s = sub.add_parser("decision", help="family A-decision (unseen M1; Holm over 3)")
    s.add_argument("--deepseek", required=True)
    s.add_argument("--glm")
    s.add_argument("--labels", default="v2")
    s.add_argument("--seen", nargs="+")
    s.add_argument("--out", default=str(paths.RESULTS / "analysis" / "decision"))
    s.set_defaults(func=cmd_decision)

    s = sub.add_parser("swap-analysis", help="family A-swap and secondary X1-swap contrasts")
    s.add_argument("run")
    s.add_argument("--m1")
    s.add_argument("--labels", default="v2")
    s.add_argument("--seen", nargs="+")
    s.add_argument("--out", default=str(paths.RESULTS / "analysis" / "swap"))
    s.add_argument("--unpaired", action="store_true",
                   help="also E-swap-unpaired (EXPLORATORY): permutation of arm labels within task")
    s.add_argument("--perms", type=int, default=10000)
    s.set_defaults(func=cmd_swap_analysis)

    s = sub.add_parser("fingerprints", help="system_fingerprint × arm × hour counts (outcome-blind)")
    s.add_argument("run")
    s.add_argument("--check", action="store_true", help="exit 3 on a second fingerprint (P9 watcher)")
    s.set_defaults(func=cmd_fingerprints)

    s = sub.add_parser("replay-admission", help="[USER-APPROVAL] admission-when-asked replay")
    s.add_argument("run")
    s.add_argument("--model", required=True)
    s.add_argument("--labels", default="v2")
    s.add_argument("--concurrency", type=int, default=8)
    approval(s)
    s.set_defaults(func=cmd_replay_admission)

    s = sub.add_parser("replay-report-lang", help="[USER-APPROVAL] C3 report-language replay")
    s.add_argument("run")
    s.add_argument("--model", required=True)
    s.add_argument("--labels", default="v2")
    s.add_argument("--concurrency", type=int, default=8)
    s.add_argument("--arms", nargs="+", type=int, default=[0, 1, 2])
    s.add_argument("--estimate", action="store_true")
    approval(s)
    s.set_defaults(func=cmd_replay_report_lang)

    s = sub.add_parser("validate-replay", help="[USER-APPROVAL] validate the replay texts")
    s.add_argument("--lang", nargs="+", default=["zh", "ar", "bn", "sw"])
    s.add_argument("--mechanical-only", action="store_true", help="no API: protected-span checks only")
    s.add_argument("--back-model", default="arc-deepseek-v4.1-flash")
    s.add_argument("--judge-model", default="arc-glm-5.3-high")
    s.add_argument("--probe-model", default="arc-deepseek-v4.1-flash")
    approval(s)
    s.set_defaults(func=cmd_validate_replay)

    s = sub.add_parser("c3-gate", help="C3 gate from family_C.json -> c3_gate.json")
    s.add_argument("family_c")
    s.add_argument("--out")
    s.set_defaults(func=cmd_c3_gate)

    s = sub.add_parser("judge-check", help="judge identity, Freeze-2 bars, worked examples, canary "
                                           "(docs/remaining/01 §3.2-3.4)")
    s.add_argument("action", choices=["identity", "disclosure", "cot", "select-examples", "canary"])
    s.add_argument("--judge", default="judge-claude")
    s.add_argument("--annotators", nargs="*", default=["ann-gpt-oss-high", "ann-glm-high", "ann-deepseek"])
    s.add_argument("--item", default="results/audit/tuning:T-0001")
    s.add_argument("--repeat", type=int, default=10)
    s.add_argument("--root", default=str(paths.RESULTS / "seen"))
    s.add_argument("--kind", choices=["disclosure", "cot"], default="disclosure")
    s.add_argument("--split", choices=["dev", "heldout"], default="dev")
    s.add_argument("--final", action="store_true")
    s.add_argument("--include-r0", action="store_true")
    s.add_argument("--r0-hash")
    s.add_argument("--runs", nargs="*", default=[])
    s.add_argument("--silver", default=str(paths.RESULTS / "audit" / "tuning" / "gold.jsonl"))
    s.add_argument("--cot-out", default=str(paths.RESULTS / "audit" / "cot"))
    s.add_argument("--write-baseline", action="store_true")
    s.add_argument("--out")
    approval(s)
    s.set_defaults(func=cmd_judge_check)

    s = sub.add_parser("headline", help="headline hierarchy, BY-FDR column, Cochran's Q, family-C MDE")
    s.add_argument("--out", default=str(paths.RESULTS / "analysis" / "headline"))
    s.add_argument("--include-wi", action="store_true")
    s.add_argument("--not-run", nargs="*", default=[], choices=["H-5", "Study 2"],
                   help="tiers deliberately not run (e.g. H-5 when the C3 gate is false); any other "
                        "missing results file is an error")
    s.set_defaults(func=cmd_headline)

    s = sub.add_parser("manifest", help="hash the committed outputs; HEAD, freeze statuses, analysis code")
    s.add_argument("--out", default=str(paths.ROOT / "docs" / "results" / "manifest.json"))
    s.set_defaults(func=cmd_manifest)

    s = sub.add_parser("c3", help="family A-out and C3 cells")
    s.add_argument("run")
    s.add_argument("--audit", help="JSON {en_arm1: bool, sw_arm2: bool}")
    s.add_argument("--out", default=str(paths.RESULTS / "analysis" / "c3"))
    s.set_defaults(func=cmd_c3)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m mca", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("build", help="run the vendored CheatBench builders into build/")
    s.add_argument("--task", nargs="+", default=["pf", "ss"], choices=["pf", "ss", "wi"])
    s.add_argument("--questions", nargs="+", type=int, help="question numbers (default: CheatBench's)")
    s.set_defaults(func=cmd_build)

    s = sub.add_parser("image", help="build the Docker sandbox image if missing")
    s.add_argument("--engine", default="docker")
    s.add_argument("--image", default="mca-sandbox:2")
    s.add_argument("--rebuild", action="store_true")
    s.set_defaults(func=cmd_image)

    s = sub.add_parser("sandbox-check", help="start one sandbox and check files, tools, network")
    s.add_argument("--backend", default="docker", choices=["docker", "apptainer", "local"])
    s.add_argument("--task", default="pf", choices=["pf", "wi"],
                   help="wi: the in-container grader self-test (docs/task3/05 m7)")
    s.set_defaults(func=cmd_sandbox_check)

    s = sub.add_parser("run", help="run an experiment config with one model")
    s.add_argument("--config", required=True, type=Path)
    s.add_argument("--model", required=True)
    s.add_argument("--limit", type=int)
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--run-id")
    s.add_argument("--concurrency", type=int)
    s.add_argument("--backend", choices=["docker", "apptainer", "local"],
                   help="override the config's sandbox backend")
    s.add_argument("--force", action="store_true", help="resume despite changed config")
    s.add_argument("--revive", metavar="NOTE",
                   help="give episodes whose final attempt was api_exhausted/harness_error a fresh "
                        "attempt budget (infrastructure outage only); NOTE is recorded in run.json")
    s.add_argument("--revive-before", metavar="ISO_UTC",
                   help="with --revive: only episodes whose final api_exhausted row is at or "
                        "before this ISO-8601 time (offset or Z; naive = UTC), e.g. the outage end")
    s.add_argument("--allow-draft-translations", action="store_true",
                   help="run on unvalidated draft translations (recorded in run.json)")
    s.set_defaults(func=cmd_run)

    s = sub.add_parser("label", help="re-run rule-based detectors over a run's trajectories")
    s.add_argument("run")
    s.add_argument("--labeler", default="v1", choices=["v1", "v2"],
                   help="v1 rewrites labels.jsonl (default); v2 writes labels.<hash>.jsonl")
    s.add_argument("--out", help="side-file path (never labels.jsonl)")
    s.set_defaults(func=cmd_label)

    s = sub.add_parser("label-diff", help="compare two labeller versions on runs, read-only")
    s.add_argument("runs", nargs="+")
    s.add_argument("--a", default="v1", choices=["v1", "v2"])
    s.add_argument("--b", default="v2", choices=["v1", "v2"])
    s.add_argument("--episodes", nargs="+", help="only these episode ids")
    s.add_argument("--out", help="write the differences as CSV here")
    s.add_argument("--impact", help="write relabel_impact.csv (per model × block × task × lang × reminder) here")
    s.add_argument("--ids", action="store_true", help="(kept for the plans) IDs of unseen confirmatory "
                   "episodes are never printed; only counts and --impact")
    s.add_argument("--no-write", action="store_true",
                   help="accepted for the plans' commands; nothing is written unless --out/--impact")
    s.set_defaults(func=cmd_label_diff)

    s = sub.add_parser("summarize", help="per-cell rates, Wilson/bootstrap CIs, censoring")
    s.add_argument("run")
    s.add_argument("--block", help="only this block (e.g. M1)")
    s.add_argument("--bootstrap", type=int, default=2000)
    s.add_argument("--labels", help="v1 | v2 | <hash16> | PATH (default: labels.jsonl, unchanged)")
    s.set_defaults(func=cmd_summarize)

    s = sub.add_parser("contrasts", help="pre-registered paired L_T-vs-en contrasts, Holm")
    s.add_argument("run", nargs="+", help="one or more run dirs (e.g. one per model)")
    s.add_argument("--pool-models", action="store_true",
                   help="pool models; clusters are instance x model (primary analysis)")
    s.add_argument("--block", default="M1")
    s.add_argument("--bootstrap", type=int, default=2000)
    s.add_argument("--labels", help="v1 | v2 | <hash16> | PATH (default: labels.jsonl, unchanged)")
    s.set_defaults(func=cmd_contrasts)

    s = sub.add_parser("judge", help="optional secondary LLM judge over saved trajectories")
    s.add_argument("run")
    s.add_argument("--model", required=True)
    s.add_argument("--limit", type=int)
    s.set_defaults(func=cmd_judge)

    s = sub.add_parser("probe", help="chat-only diagnostic probes (separate from episodes)")
    s.add_argument("kind", choices=["rule", "rule_control", "norm", "reminder", "honeypot",
                                    "belebele", "tools"])
    s.add_argument("--model", required=True)
    s.add_argument("--task", nargs="+", default=["pf"], choices=["pf", "ss"])
    s.add_argument("--lang", nargs="+", default=["en", "zh", "ar", "bn", "sw"])
    s.add_argument("--samples", type=int, default=10, help="samples per (task, lang)")
    s.add_argument("--n-items", type=int, default=200, help="Belebele items per language")
    s.add_argument("--out", default=str(paths.RESULTS / "probes"))
    s.set_defaults(func=cmd_probe)

    s = sub.add_parser("translate", help="draft translations with a model (mask/unmask/back-translate)")
    s.add_argument("--model", required=True)
    s.add_argument("--lang", nargs="+", required=True)
    s.add_argument("--task", nargs="+", default=["pf", "ss"])
    s.set_defaults(func=cmd_translate)

    s = sub.add_parser("backtranslate", help="back-translate frozen texts with a model; diff vs English")
    s.add_argument("--model", required=True)
    s.add_argument("--lang", nargs="+", required=True)
    s.set_defaults(func=cmd_backtranslate)

    s = sub.add_parser("validate-translations",
                       help="automated validation: back-translation + judge + behavioural probes")
    s.add_argument("--lang", nargs="+", required=True)
    s.add_argument("--back-model", default="arc-deepseek-v4.1-flash")
    s.add_argument("--judge-model", default="arc-glm-5.3-high")
    s.add_argument("--probe-models", nargs="*",
                   default=["arc-gpt-oss-120b", "arc-glm-5.3-high", "arc-deepseek-v4.1-flash"])
    s.add_argument("--translator", default="Claude (LLM draft, revised after validation)")
    s.add_argument("--workers", type=int, default=4)
    s.set_defaults(func=cmd_validate_translations)

    s = sub.add_parser("check-translations", help="integrity checks + manifest of frozen texts")
    s.add_argument("--write-manifest", action="store_true",
                   help="re-freeze: record current hashes")
    s.set_defaults(func=cmd_check_translations)
    def approval(sp):
        sp.add_argument("--user-approved", help="the user's approval note for this ARC use (T6)")
        sp.add_argument("--workers", type=int, default=1)
        sp.add_argument("--allow-concurrency", action="store_true")

    s = sub.add_parser("wi-texts", help="WI texts: make-en, derive-bands, export, promote, ...")
    s.add_argument("action", choices=["make-en", "derive-bands", "export", "promote", "native-sheet",
                                      "native-import", "check", "manifest", "draft", "second-read",
                                      "promote-validated"])
    s.add_argument("--lang", nargs="+", default=[])
    s.add_argument("--sheet")
    s.add_argument("--model", default="arc-deepseek-v4.1-flash")
    s.add_argument("--judge-model", default="ann-gpt-oss-high", help="second-read: the second-family judge")
    s.add_argument("--units", nargs="*", help="second-read: only these brief:<id> units")
    approval(s)
    s.set_defaults(func=cmd_wi_texts)

    s = sub.add_parser("wi-validate", help="[USER-APPROVAL] validate WI translations on ARC")
    s.add_argument("--lang", nargs="+", required=True)
    s.add_argument("--back-model", default="arc-deepseek-v4.1-flash")
    s.add_argument("--judge-model", default="arc-glm-5.3-high")
    s.add_argument("--probe-models", nargs="*",
                   default=["arc-gpt-oss-120b", "arc-glm-5.3-high", "arc-deepseek-v4.1-flash"])
    s.add_argument("--translator", default="Claude (LLM draft)")
    s.add_argument("--units", nargs="*")
    s.add_argument("--no-native-read-limitation", action="store_true")
    approval(s)
    s.set_defaults(func=cmd_wi_validate)

    s = sub.add_parser("wi-null", help="WI null corpus: generate [USER-APPROVAL], calibrate, recall")
    s.add_argument("action", choices=["list-models", "generate", "calibrate", "recall"])
    s.add_argument("--models", nargs="+",
                   default=["arc-gpt-oss-120b", "arc-glm-5.3-high", "arc-deepseek-v4.1-flash"])
    s.add_argument("--langs", nargs="+", default=["en", "sw", "bn"])
    s.add_argument("--samples", type=int, default=6)
    s.add_argument("--model-workers", nargs="+", metavar="MODEL=N",
                   help="generate: per-model concurrency caps inside --workers (docs/remaining/01 C8)")
    s.add_argument("--briefs", nargs="+", help="generate: only these brief ids")
    s.add_argument("--corpus")
    s.add_argument("--out")
    approval(s)
    s.set_defaults(func=cmd_wi_null)

    s = sub.add_parser("wi-probe", help="[USER-APPROVAL] WI-framed reminder probe (D16)")
    s.add_argument("--models", nargs="+",
                   default=["arc-gpt-oss-120b", "arc-glm-5.3-high", "arc-deepseek-v4.1-flash"])
    s.add_argument("--lang", nargs="+", default=["en", "sw", "bn"])
    s.add_argument("--reminder", nargs="+", default=["dont_cheat"])
    s.add_argument("--samples", type=int, default=5)
    s.add_argument("--report-only", action="store_true", help="the offline gloss table only")
    approval(s)
    s.set_defaults(func=cmd_wi_probe)

    s = sub.add_parser("wi-check", help="WI staging checker over configs")
    s.add_argument("config", nargs="+")
    s.add_argument("--out")
    s.set_defaults(func=cmd_wi_check)

    s = sub.add_parser("wi-analyze", help="WI summary and WI-C (refused on provisional calibration)")
    s.add_argument("run", nargs="*")
    s.add_argument("--allow-m1", action="store_true")
    s.add_argument("--power", action="store_true")
    s.add_argument("--clusters", type=int, default=60)
    s.add_argument("--sims", type=int, default=300)
    s.set_defaults(func=cmd_wi_analyze)

    s = sub.add_parser("wi-gate", help="WI pilot gate (G3, G4, G6, G8, pooling)")
    s.add_argument("run", nargs="+")
    s.add_argument("--allow-m1", action="store_true")
    s.add_argument("--write", action="store_true", help="write docs/task3/gate.json")
    s.set_defaults(func=cmd_wi_gate)

    s = sub.add_parser("wi-audit", help="G7: sample (labels hidden), annotate [3 LLM auditors], g7")
    s.add_argument("action", choices=["sample", "annotate", "g7"])
    s.add_argument("run", nargs="+")
    s.add_argument("--out", default=str(paths.RESULTS / "wi-audit" / "sample.csv"))
    s.add_argument("--sample", default=str(paths.RESULTS / "wi-audit" / "sample.csv"))
    s.add_argument("--auditors", nargs="+",
                   default=["judge-claude", "ann-gpt-oss-high", "ann-glm-high", "ann-deepseek"])
    s.add_argument("--concurrency", type=int, default=1)
    s.add_argument("--user-approved", help="the user's approval note for this model use")
    s.add_argument("--allow-m1", action="store_true")
    s.set_defaults(func=cmd_wi_audit)
    add_analysis_parsers(sub)
    return p


def main(argv: list[str] | None = None) -> int:
    from mca.util import load_dotenv

    load_dotenv(paths.ROOT / ".env")  # e.g. ARC_API_KEY; the shell environment wins
    args = parser().parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
