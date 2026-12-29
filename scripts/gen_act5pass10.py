#!/usr/bin/env python3
"""Generate looser protein-DNA AIR restraints for the unbound-unbound benchmark.

Scheme (asymmetric, less optimal than the exact true-interface contacts):
  - protein interface residues at 5 A  -> ACTIVE
  - DNA     interface residues at 10 A -> PASSIVE
Each active protein residue is ambiguously restrained to the OR of all passive DNA
residues (2.0 2.0 0.0). No restraints originate from the DNA side.

Interface residues come from `haddock-restraints interface <target.pdb> <cutoff>`.
Chains are classified protein/DNA from the target PDB residue names (ATOM records),
so multi-protein-chain complexes and multi-strand DNA are handled by union.

Run from the repository root (so <CASE>/<CASE>_target.pdb is reachable). It writes
<CASE>/<CASE>_u_act5pass10.tbl for every complex. Stdlib only, plus the
haddock-restraints binary on PATH (https://github.com/haddocking/haddock-restraints).
"""
import re
import subprocess
import sys
from pathlib import Path

AA = {"ALA", "ARG", "ASN", "ASP", "CYS", "GLN", "GLU", "GLY", "HIS", "ILE", "LEU",
      "LYS", "MET", "PHE", "PRO", "SER", "THR", "TRP", "TYR", "VAL"}
NUC = {"DA", "DC", "DG", "DT", "DU", "DA5", "DA3", "DC5", "DC3", "DG5", "DG3",
       "DT5", "DT3", "A", "C", "G", "U"}
SUFFIX = "_u_act5pass10.tbl"
HR = "haddock-restraints"
ROOT = Path(".")


def classify(pdb):
    """chain id -> 'protein' | 'dna' | 'other' (from ATOM residue names)."""
    names = {}
    seen = set()
    for line in pdb.read_text(errors="replace").splitlines():
        if not line.startswith("ATOM"):
            continue
        ch, key, rn = line[21], line[21:27], line[17:20].strip()
        if key in seen:
            continue
        seen.add(key)
        names.setdefault(ch, []).append(rn)
    out = {}
    for ch, ns in names.items():
        naa = sum(n in AA for n in ns)
        nnuc = sum(n in NUC for n in ns)
        out[ch] = "protein" if naa > len(ns) / 2 else "dna" if nnuc > len(ns) / 2 else "other"
    return out


def interface(pdb, cutoff):
    """chain id -> [resid, ...] from haddock-restraints interface."""
    r = subprocess.run([HR, "interface", str(pdb), str(cutoff)],
                       capture_output=True, text=True)
    res = {}
    for line in r.stdout.splitlines():
        m = re.match(r"Chain (\S+): \[(.*)\]", line)
        if m:
            res[m.group(1)] = [int(x) for x in m.group(2).split(",") if x.strip()]
    return res


def main():
    ok = skipped = 0
    for case_dir in sorted(p for p in ROOT.iterdir() if p.is_dir()):
        case = case_dir.name
        target = case_dir / f"{case}_target.pdb"
        if not target.is_file():
            print(f"{case}: no target.pdb, skip", file=sys.stderr)
            skipped += 1
            continue
        cls = classify(target)
        act = interface(target, 5.0)
        pas = interface(target, 10.0)
        prot = [(ch, r) for ch, rs in sorted(act.items()) if cls.get(ch) == "protein" for r in rs]
        dna = [(ch, r) for ch, rs in sorted(pas.items()) if cls.get(ch) == "dna" for r in rs]
        if not prot or not dna:
            print(f"{case}: prot_act={len(prot)} dna_pass={len(dna)} -> skip", file=sys.stderr)
            skipped += 1
            continue
        lines = [f"! {case}: protein interface (5A) ACTIVE -> DNA interface (10A) PASSIVE", "!"]
        for pc, pr in prot:
            ors = "\n     or\n".join(f"        ( resid {d} and segid {dc})" for dc, d in dna)
            lines += [f"assign ( resid {pr} and segid {pc})", "       (", ors, "       )  2.0 2.0 0.0", "!"]
        (case_dir / f"{case}{SUFFIX}").write_text("\n".join(lines) + "\n")
        pchains = sorted({c for c, _ in prot})
        dchains = sorted({c for c, _ in dna})
        print(f"{case}: prot {pchains} act={len(prot)} | dna {dchains} pass={len(dna)}")
        ok += 1
    print(f"\nwrote {ok} restraint files, skipped {skipped}", file=sys.stderr)


if __name__ == "__main__":
    main()
