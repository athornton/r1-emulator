### New features

- GENIE programs plot on the scope with `EXECUTE SCOPE(...)`, in both dialects: vectors against each other or against their index, with ranges, projections, axes, a grid and labels, as \*123 GRAPH's write-up gives them (102726235 p.30-31, p.48-49). SCOPE runs as transcribed from its listing (p.50-62), and a run whose programs call it loads it by itself (reconstruction `scope-load`). `programs/genie/scope.md` records where its labels differ from the write-up. `demo-1964-scope.genie` and `demo-1967-scope.genie` plot a sine and a cosine.
- \*120 FIGDSP, which draws numbers and characters on the scope, runs as transcribed, with its handwritten corrections (102726235 p.14-28). SCOPE calls it for its labels.
- BINDC (\*155), whose code is lost, has a stand-in for \*120's decimal modes (reconstruction `bindc-form`).
